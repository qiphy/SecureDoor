"""One synthetic run, isolated from the live database."""
import argparse
import json
import time
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from .database import ingest
from .init_db import connect


def events():
    now = datetime.now(timezone.utc)

    def event(kind, seconds, **values):
        stamp = (now - timedelta(seconds=seconds)).isoformat().replace('+00:00','Z')
        return 'securedoor/door01/' + kind, json.dumps(dict(
            device_id='door01', timestamp=stamp, event_id=uuid4().hex, **values)).encode()

    def scan(seconds, result, count, ms):
        return event('access', seconds, rfid_hash=('f' if result == 'DENIED' else '1')*64,
                     access_result=result, failed_attempts=count, response_time_ms=ms)

    yield scan(290, 'GRANTED', 0, 320)
    for seconds, door, lock in [(289,'CLOSED','UNLOCKED'), (245,'OPEN','UNLOCKED'),
                                (190,'CLOSED','UNLOCKED'), (189,'CLOSED','LOCKED')]:
        yield event('status', seconds, door_state=door, lock_state=lock)
    for count, ms in enumerate([280,310,290,300,310], 1):
        yield scan(146-20*count, 'DENIED', count, ms)
    yield event('security',45,event_type='LOCKOUT_STARTED',severity='HIGH')
    yield scan(39,'BLOCKED',5,120)
    yield event('security',15,event_type='LOCKOUT_ENDED',severity='LOW')
    yield scan(10,'GRANTED',0,330)
    yield event('status',9,door_state='CLOSED',lock_state='UNLOCKED')
    yield event('status',2,door_state='CLOSED',lock_state='LOCKED')
    yield event('heartbeat',0)


def replay(db, delay=time.sleep):
    # Give each important change at least one Grafana refresh interval.
    items = list(events())
    items.pop()
    for i, (topic,payload) in enumerate(items):
        if i in (0, 4, 8, 12, 15):
            ingest(db, *list(events())[-1])
        data = json.loads(payload)
        data['timestamp'] = datetime.now(timezone.utc).isoformat().replace('+00:00','Z')
        ingest(db,topic,json.dumps(data).encode())
        print(data.get('event_type') or data.get('access_result') or
              (data['door_state'] + ' ' + data['lock_state']), flush=True)
        delay([1,6,6,1,6,2,2,2,2,1,6,6,6,1,6,0][i])
    ingest(db,*list(events())[-1])


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--paced',action='store_true')
    args = parser.parse_args()
    db = connect('.local/demo.db')
    with db:
        for i, name in enumerate(['Kyle','Kuan Qi','Hany','Shan Jie'], 1):
            db.execute('INSERT INTO users(username,rfid_hash,role) VALUES(?,?,?) ON CONFLICT(rfid_hash) DO NOTHING',
                       (name,str(i)*64,'Admin' if i == 1 else 'Resident'))
    if args.paced:
        replay(db)
    else:
        print(sum(ingest(db,*item) for item in events()), 'simulated updates applied')
    db.close()
