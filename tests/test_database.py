import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest

from database.database import Invalid, ingest
from database.init_db import connect
from database.test_data import events


class Audit(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)/'audit.db'
        self.db = connect(self.path)
        self.addCleanup(self.db.close)
        self.items = list(events())

    def test_replay_restart(self):
        for item in self.items:
            self.assertTrue(ingest(self.db,*item))
        self.db.close()
        db = connect(self.path)
        self.addCleanup(db.close)
        for item in self.items:
            self.assertFalse(ingest(db,*item))
        self.assertEqual(db.execute('SELECT count(*),max(response_time_ms) FROM access_logs').fetchone(), (8,330))
        self.assertEqual(db.execute('PRAGMA integrity_check').fetchone(), ('ok',))
        self.assertEqual(self.path.stat().st_mode & 0o777,0o600)

    def test_lookup(self):
        self.db.execute("INSERT INTO users(username,role,rfid_hash) VALUES('Test','Resident',?)",('1'*64,))
        for item in self.items:
            ingest(self.db,*item)
        self.assertEqual(self.db.execute('SELECT count(user_id),count(*) FROM access_logs').fetchone(),(3,8))
        with self.assertRaises(sqlite3.IntegrityError):
            self.db.execute('DELETE FROM users')

    def test_bad_data(self):
        topic,payload = self.items[0]
        for change in [dict(device_id='other'),dict(rfid_hash='UID'),dict(raw_uid='123'),
                       dict(timestamp='2026-02-30T00:00:00Z'),dict(response_time_ms=True),
                       dict(failed_attempts=-1),dict(access_result='INVALID'),dict(event_id='')]:
            with self.assertRaises(Invalid):
                ingest(self.db,topic,json.dumps(dict(json.loads(payload),**change)).encode())
        for bad in [b'[]', b'{}', b'\xff', b'{'*5000,b'{"x":1,"x":2}']:
            with self.assertRaises(Invalid):
                ingest(self.db,topic,bad)
        self.assertEqual(self.db.execute('SELECT count(*) FROM access_logs').fetchone()[0],0)

    def test_old_heartbeat(self):
        topic,payload = self.items[-1]
        ingest(self.db,topic,payload)
        old = dict(json.loads(payload),event_id='old',timestamp='2020-01-01T00:00:00Z')
        self.assertFalse(ingest(self.db,topic,json.dumps(old).encode()))

    def test_dashboard(self):
        panels = json.loads(Path('dashboard/securedoor_dashboard.json').read_text())['panels']
        for item in self.items:
            ingest(self.db,*item)
        results = {}
        for panel in panels:
            sql = panel['targets'][0]['rawQueryText'].replace('${__from}','0').replace('${__to}','4102444800000')
            results[panel['title']] = self.db.execute(sql).fetchall()
        for title,count in [('Scans',8),('Granted',2),('Denied',5),('Blocked',1),('Lockouts',1),('Over 2 s',0)]:
            self.assertEqual(results[title],[(count,)])
        self.db.executescript(Path('database/queries.sql').read_text())
