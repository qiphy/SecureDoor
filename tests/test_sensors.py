import json
import sqlite3
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from database.mqtt_logger import on_message


@patch.dict('os.environ', MQTT_DOOR01_PRESENCE='1')
class SensorTest(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(':memory:')
        self.addCleanup(self.db.close)
        self.db.executescript(Path('database/schema.sql').read_text())
        panels = json.loads(Path('dashboard/securedoor_dashboard.json').read_text())['panels']
        self.queries = [panels[i]['targets'][0]['rawQueryText'] for i in (0,1,3)]

    def panels(self):
        return tuple(self.db.execute(q).fetchone()[0] for q in self.queries)

    def send(self, sec, lock='locked', reed=False, retain=False, corrected=False):
        ts = f'2025-01-01T00:00:{sec:02d}.000Z' if sec is not None else None
        if reed:
            data = dict(id='01-1-000003', ts=ts, forced=True, state='open')
        else:
            data = dict(ts=ts, door='closed', lock=lock, rfid=True, rssi=-85, buf=0, drop=0)
        if corrected:
            data['reed_closed_high'] = True
        msg = SimpleNamespace(topic='door/01/' + ('reed' if reed else 'heartbeat'),
                              payload=json.dumps(data).encode(), qos=0, retain=retain)
        on_message(None, self.db, msg)

    def test_lockout_transitions(self):
        self.send(1, 'unlocked')
        self.assertEqual(self.panels(), ('CLOSED','UNLOCKED','NORMAL'))
        self.send(5, 'lockout')
        self.send(10, 'lockout')
        self.send(2)
        self.assertEqual(self.panels(), ('CLOSED','LOCKED','ACTIVE'))
        self.send(15)
        self.assertEqual(self.panels(), ('CLOSED','LOCKED','NORMAL'))
        self.assertEqual(self.db.execute('SELECT event_type FROM security_events ORDER BY timestamp').fetchall(),
                         [('LOCKOUT_STARTED',), ('LOCKOUT_ENDED',)])

    def test_reed_replay(self):
        self.send(1)
        self.send(3, reed=True)
        self.assertEqual(self.panels(), ('OPEN','LOCKED','NORMAL'))
        self.send(6)
        self.send(3, reed=True)
        self.assertEqual(self.panels(), ('CLOSED','LOCKED','NORMAL'))
        self.assertEqual(self.db.execute('SELECT forced FROM reed_events').fetchall(), [(1,)])

    def test_unknown_and_clock_sync(self):
        with self.assertLogs(level='WARNING'):
            self.send(1, retain=True)
            self.send(2, 'broken')
        self.assertEqual(self.panels(), ('UNKNOWN',)*3)
        self.send(None)
        self.assertEqual(self.panels(), ('CLOSED','LOCKED','NORMAL'))

    @patch.dict('os.environ', DOOR01_INVERT_LEGACY_REED='1')
    def test_reed_polarity(self):
        self.send(1)
        self.assertEqual(self.panels(), ('OPEN','LOCKED','NORMAL'))
        self.send(2, reed=True)
        self.assertEqual(self.panels()[0], 'CLOSED')
        self.assertEqual(self.db.execute('SELECT forced FROM reed_events').fetchone(), (0,))
        self.send(3, corrected=True)
        self.assertEqual(self.panels()[0], 'CLOSED')
        self.db.execute('DELETE FROM reed_events')
        self.send(4, reed=True, corrected=True)
        self.assertEqual(self.panels()[0], 'OPEN')
        self.assertEqual(self.db.execute('SELECT forced FROM reed_events').fetchone(), (1,))
