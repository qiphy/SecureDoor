import json
import sqlite3
import unittest
from pathlib import Path
from database.cards import enroll
from database.controller import decide


class CardTest(unittest.TestCase):
    def test_live_only(self):
        db = sqlite3.connect(':memory:')
        self.addCleanup(db.close)
        db.executescript(Path('database/schema.sql').read_text())
        scan = dict(id='01-3-000001', ts='2026-01-01T00:00:00.000Z', mode='live', card='a'*16)
        enroll(db, scan['card'])
        def check(age=1, **changes):
            return decide(db, json.dumps(scan | changes).encode(), 1767225600 + age)
        self.assertIsNone(check(mode='lockout'))
        self.assertIsNone(check(mode='offline'))
        self.assertIsNone(check(4))
        self.assertEqual(check()['cmd'], 'unlock')
        self.assertIsNone(check())
        self.assertEqual(check(id='01-3-000002', card='b'*16)['cmd'], 'deny')
        db.execute('UPDATE users SET is_active=0')
        db.commit()
        self.assertEqual(check(id='01-3-000003')['cmd'], 'deny')
