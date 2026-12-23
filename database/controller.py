"""Respond only to current Door 01 scans. Run separately from the audit logger."""
import json
import logging
import os
import re
import time
from datetime import datetime

import paho.mqtt.client as mqtt

from .cards import fingerprint
from .database import unique
from .init_db import connect, DEFAULT


FAILURE_LIMIT = 5
LOCKOUT_SECONDS = 60


def decide(db, payload, now):
    if len(payload) > 512:
        return
    scan = json.loads(payload.decode('utf8'), object_pairs_hook=unique)
    if type(scan) is not dict or set(scan) != {'id', 'ts', 'card', 'mode'}:
        return
    if scan['mode'] not in ('live', 'lockout') or not re.fullmatch(r'01-[0-9]{1,10}-[0-9]{6,10}', scan['id']):
        return
    key = fingerprint(scan['card'])
    if not re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}\.[0-9]{3}Z', scan['ts']):
        return
    stamp = datetime.fromisoformat(scan['ts'][:-1] + '+00:00').timestamp()
    if not -1 <= now - stamp < 3:
        return
    with db:
        db.execute('BEGIN IMMEDIATE')
        user = db.execute('SELECT user_id,is_active FROM users WHERE rfid_hash=?', (key,)).fetchone()
        event = 'door-' + scan['id']
        state = db.execute("""SELECT failures,locked_until FROM access_policy_state
                              WHERE device_id='door01'""").fetchone()
        failures, until = state or (0, 0)
        if until and now >= until:
            failures, until = 0, 0
        if scan['mode'] == 'lockout' and not until:
            # Firmware can also be locked independently of the Pi.
            return
        if until:
            result, cmd = 'BLOCKED', 'deny'
        elif user and user[1]:
            result, cmd, failures = 'GRANTED', 'unlock', 0
        else:
            failures += 1
            result, cmd = 'DENIED', 'deny'
            if failures >= FAILURE_LIMIT:
                until = now + LOCKOUT_SECONDS
                cmd = 'lockout'
        inserted = db.execute("""INSERT INTO access_logs
            (event_id,timestamp,device_id,user_id,rfid_hash,access_result,failed_attempts,response_time_ms)
            VALUES (?,?,'door01',?,?,?,?,?) ON CONFLICT(event_id) DO NOTHING""",
            (event, scan['ts'], user[0] if user else None, key, result, failures,
             max(0, int((now-stamp)*1000))))
        if not inserted.rowcount:
            return
        # Commit the counter only for a new event, alongside its audit row.
        db.execute("""INSERT OR REPLACE INTO access_policy_state
                      VALUES ('door01',?,?)""", (failures, until))
    if scan['mode'] == 'lockout':
        return  # already denied by firmware, never restart its timer
    reply = dict(cmd=cmd, req=scan['id'], exp=int(stamp+3))
    if cmd == 'lockout':
        reply['secs'] = LOCKOUT_SECONDS
    return reply


def on_message(client, db, msg):
    if msg.topic != 'door/01/access' or msg.retain or msg.qos != 1:
        return
    try:
        reply = decide(db, msg.payload, time.time())
    except (ValueError, TypeError, OverflowError):
        logging.warning('Ignored invalid or unsynchronized scan')
        return
    if reply and int(time.time()) <= reply['exp']:
        # QoS 0 avoids queuing door commands across reconnects.
        info = client.publish('door/01/cmd', json.dumps(reply), qos=0, retain=False)
        if info.rc != mqtt.MQTT_ERR_SUCCESS:
            logging.error('Command delivery failed')


def on_connect(client, db, flags, reason, properties):
    if reason.is_failure:
        raise RuntimeError('Controller login failed')
    client.subscribe('door/01/access', qos=1)


def on_subscribe(client, db, mid, reasons, properties):
    if not reasons or reasons[0].value != 1:
        raise RuntimeError('Controller subscription rejected')
    logging.info('Listening for Door 01 scans')


if __name__ == '__main__':
    logging.basicConfig(level=logging.INFO)
    db = connect(DEFAULT)
    db.execute('PRAGMA busy_timeout=250')
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, 'securedoor-controller',
                         clean_session=True, userdata=db)
    client.username_pw_set(os.environ['MQTT_USER'], os.environ['MQTT_PASSWORD'])
    client.on_connect = on_connect
    client.on_subscribe = on_subscribe
    client.on_message = on_message
    client.connect('127.0.0.1', 1883)
    client.loop_forever()
