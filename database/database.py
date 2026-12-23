"""Validate the wire contract before touching audit tables."""
import json
import re
from datetime import datetime, timezone, timedelta

INCIDENTS = {
    'LOCKOUT_STARTED': 'Five consecutive failures',
    'LOCKOUT_ENDED': 'Access checks resumed',
    'DOOR_LEFT_OPEN': 'Door open beyond threshold',
    'DEVICE_OFFLINE': 'Device disconnected',
    'DEVICE_ONLINE': 'Device reconnected',
}
FIELDS = {
    'access': ('access_logs', 'rfid_hash access_result failed_attempts response_time_ms'),
    'status': ('door_status', 'door_state lock_state'),
    'security': ('security_events', 'event_type severity'),
    'heartbeat': ('device_health', ''),
}


class Invalid(ValueError):
    pass


def unique(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise Invalid
    return obj


def ingest(db, topic, payload):
    match = re.fullmatch(r'securedoor/([A-Za-z0-9_-]{1,40})/(access|status|security|heartbeat)', topic)
    if not match or len(payload) > 4096:
        raise Invalid
    device, kind = match.groups()
    table, fields = FIELDS[kind]
    try:
        data = json.loads(payload.decode('utf8'), object_pairs_hook=unique)
        if type(data) != dict or set(data) != set(fields.split() + ['event_id','device_id','timestamp']):
            raise Invalid
        for key, value in data.items():
            if key in ('failed_attempts','response_time_ms'):
                if type(value) != int or not 0 <= value <= 2147483647:
                    raise Invalid
            elif type(value) != str:
                raise Invalid
        if data['device_id'] != device or not re.fullmatch('[A-Za-z0-9_-]{1,100}', data['event_id']):
            raise Invalid
        stamp = data['timestamp']
        if not re.fullmatch(r'\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d{1,6})?Z', stamp):
            raise Invalid
        dt = datetime.fromisoformat(stamp[:-1] + '+00:00')
        if dt > datetime.now(timezone.utc) + timedelta(seconds=30):
            raise Invalid
        data['timestamp'] = dt.isoformat(timespec='microseconds').replace('+00:00','Z')
        if kind == 'access':
            if not re.fullmatch('[a-f0-9]{64}', data['rfid_hash']) or data['access_result'] not in ('GRANTED','DENIED','BLOCKED'):
                raise Invalid
        elif kind == 'status':
            if data['door_state'] not in ('OPEN','CLOSED') or data['lock_state'] not in ('LOCKED','UNLOCKED'):
                raise Invalid
        elif kind == 'security':
            if data['severity'] not in ('LOW','MEDIUM','HIGH'):
                raise Invalid
            data['description'] = INCIDENTS[data['event_type']]
    except (ValueError, KeyError, RecursionError, OverflowError):
        raise Invalid from None

    # Names come only from the exact field sets above. Values are always bound.
    with db:
        if kind == 'access':
            row = db.execute('SELECT user_id FROM users WHERE rfid_hash=?', (data['rfid_hash'],)).fetchone()
            data['user_id'] = row[0] if row else None
        sql = f"INSERT INTO {table} ({','.join(data)}) VALUES ({','.join('?' for _ in data)})"
        if kind == 'heartbeat':
            sql += (' ON CONFLICT(device_id) DO UPDATE SET timestamp=excluded.timestamp,event_id=excluded.event_id'
                    ' WHERE excluded.timestamp>device_health.timestamp AND excluded.event_id<>device_health.event_id')
        sql += ' ON CONFLICT(event_id) DO NOTHING'
        return db.execute(sql, tuple(data.values())).rowcount == 1
