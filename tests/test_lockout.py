import json
import sqlite3
import tempfile
import time
import unittest
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from database.cards import enroll
from database.controller import decide, on_message
from database.init_db import connect


class LockoutTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / 'test.db'
        self.db = connect(self.path)
        self.addCleanup(lambda: self.db.close())
        enroll(self.db, 'a'*16)
        self.start = int(time.time()) - 10

    def payload(self, seq, seconds, card='b', mode='live'):
        ts = datetime.fromtimestamp(self.start + seconds, timezone.utc)
        return json.dumps(dict(id=f'01-1-{seq:06d}', mode=mode, card=card*16,
                               ts=ts.strftime('%Y-%m-%dT%H:%M:%S.000Z'))).encode()

    def scan(self, seq, seconds, **kwargs):
        return decide(self.db, self.payload(seq, seconds, **kwargs), self.start + seconds)

    def test_threshold_restart_and_expiry(self):
        for i in range(4):
            self.assertEqual(self.scan(i, 2*i)['cmd'], 'deny')
            self.assertIsNone(self.scan(i, 2*i))
        self.db.close()
        self.db = connect(self.path)
        client = Mock()
        client.publish.return_value.rc = 0
        msg = SimpleNamespace(topic='door/01/access', retain=False, qos=1, payload=self.payload(4,8))
        with patch('database.controller.time.time', return_value=self.start + 8):
            on_message(client, self.db, msg)
            on_message(client, self.db, msg)
        client.publish.assert_called_once()
        args, opts = client.publish.call_args
        self.assertEqual(args[0], 'door/01/cmd')
        self.assertEqual(json.loads(args[1]), dict(cmd='lockout', req='01-1-000004',
                                                  secs=60, exp=self.start+11))
        self.assertFalse(opts['retain'])
        self.db.close()
        self.db = connect(self.path)
        panel = json.loads(Path('dashboard/securedoor_dashboard.json').read_text())['panels'][3]
        self.assertEqual(self.db.execute(panel['targets'][0]['rawQueryText']).fetchone(), ('ACTIVE',))
        self.assertIsNone(self.scan(5, 12, mode='lockout', card='a'))
        self.assertEqual(self.scan(6, 67, card='a')['cmd'], 'deny')
        self.assertEqual(self.scan(7, 68, card='a')['cmd'], 'unlock')
        self.assertEqual(self.db.execute('SELECT access_result FROM access_logs ORDER BY log_id').fetchall(),
                         [('DENIED',)]*5 + [('BLOCKED',)]*2 + [('GRANTED',)])

    def test_success_and_expiry_reset_failures(self):
        for i in range(4):
            self.scan(i, i*2)
        self.assertEqual(self.scan(4, 8, card='a')['cmd'], 'unlock')
        for i in range(5,9):
            self.assertEqual(self.scan(i, i*2)['cmd'], 'deny')
        self.assertEqual(self.scan(9, 18)['cmd'], 'lockout')
        self.assertEqual(self.scan(10, 78)['cmd'], 'deny')
        self.assertEqual(self.db.execute('SELECT failures FROM access_policy_state').fetchone(), (1,))
