"""Ingest Door 01 telemetry without issuing door commands."""
import json
import os
import re
from datetime import datetime, timedelta, timezone

from .database import Invalid, unique


def record(db, topic, payload):
    if len(payload) > 1024:
        raise Invalid
    try:
        data = json.loads(payload.decode('utf8'), object_pairs_hook=unique)
        if not isinstance(data, dict):
            raise Invalid
        corrected = data.pop('reed_closed_high', False)
        if type(corrected) is not bool:
            raise Invalid
        # Older firmware assumes the opposite GPIO polarity on this installation.
        invert = not corrected and os.getenv('DOOR01_INVERT_LEGACY_REED') == '1'
        now = datetime.now(timezone.utc)
        stamp = data['ts']
        if stamp is None:
            dt = now  # firmware has not synchronized its clock
        else:
            if not re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}\.[0-9]{3}Z', stamp):
                raise Invalid
            dt = datetime.fromisoformat(stamp[:-1] + '+00:00')
            if dt > now + timedelta(seconds=30):
                raise Invalid
        ts = dt.isoformat(timespec='microseconds').replace('+00:00', 'Z')
        if topic == 'door/01/reed':
            if (set(data) != {'id','ts','state','forced'} or
                    not re.fullmatch(r'01-[0-9]{1,10}-[0-9]{6,10}', data['id']) or
                    data['state'] not in ('open','closed') or type(data['forced']) is not bool):
                raise Invalid
            if invert:
                data['state'] = 'closed' if data['state'] == 'open' else 'open'
                # The old forced flag refers to the opposite transition.
                data['forced'] = False
            with db:
                db.execute("""INSERT INTO reed_events VALUES (?,?,'door01',?,?)
                              ON CONFLICT(event_id) DO NOTHING""",
                           (data['id'], ts, data['state'].upper(), data['forced']))
            return
        if (topic != 'door/01/heartbeat' or
                set(data) != {'ts','door','lock','rfid','rssi','buf','drop'} or
                type(data['rfid']) is not bool or
                any(type(data[k]) is not int for k in ('rssi','buf','drop')) or
                data['door'] not in ('open','closed') or
                data['lock'] not in ('locked','unlocked','lockout')):
            raise Invalid
    except (ValueError, TypeError, KeyError, RecursionError):
        raise Invalid from None

    door = data['door'].upper()
    active = data['lock'] == 'lockout'
    if invert:
        door = 'CLOSED' if door == 'OPEN' else 'OPEN'
    lock = 'LOCKED' if active else data['lock'].upper()
    event = 'hb01-' + dt.strftime('%Y%m%d%H%M%S%f')
    with db:
        db.execute('BEGIN IMMEDIATE')
        last = db.execute("SELECT timestamp,active FROM door_heartbeat WHERE device_id='door01'").fetchone()
        if last and ts <= last[0]:
            return
        db.execute("INSERT OR REPLACE INTO door_heartbeat VALUES ('door01',?,?,?,?)",
                   (ts, door, lock, active))
        db.execute("""INSERT INTO device_health VALUES ('door01',?,?)
                      ON CONFLICT(device_id) DO UPDATE SET timestamp=excluded.timestamp,
                      event_id=excluded.event_id WHERE excluded.timestamp>timestamp""", (event, ts))
        # Keep history compact, but refresh the snapshot on every heartbeat.
        previous = db.execute("""SELECT door_state,lock_state FROM sensor_history
                                 WHERE device_id='door01' AND timestamp<=?
                                 ORDER BY timestamp DESC LIMIT 1""", (ts,)).fetchone()
        if previous != (door, lock):
            db.execute("""INSERT INTO door_status(event_id,timestamp,device_id,door_state,lock_state)
                          VALUES (?,?,'door01',?,?)""", (event, ts, door, lock))
        if (last and last[1] != active) or (not last and active):
            kind = 'LOCKOUT_STARTED' if active else 'LOCKOUT_ENDED'
            db.execute("""INSERT INTO security_events VALUES (?,?,'door01',?,?,?)""",
                       ('lock-' + event, ts, kind, 'HIGH' if active else 'LOW',
                        'ESP32 reported lockout' if active else 'ESP32 reported normal operation'))
