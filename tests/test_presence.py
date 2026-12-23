import json
import os
import sqlite3
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from database.mqtt_logger import on_message


class PresenceTest(unittest.TestCase):
    @patch.dict(os.environ, MQTT_DOOR01_PRESENCE='1')
    def test_retained_will_and_reconnect(self):
        db = sqlite3.connect(':memory:')
        self.addCleanup(db.close)
        db.executescript(Path('database/schema.sql').read_text())
        dashboard = json.loads(Path('dashboard/securedoor_dashboard.json').read_text())
        query = dashboard['panels'][2]['targets'][0]['rawQueryText']
        self.assertEqual(db.execute(query).fetchone(), ('UNKNOWN',))
        for state, retained in [('offline', True), ('online', False), ('offline', False)]:
            msg = SimpleNamespace(topic='door/01/status', retain=retained, qos=0,
                                  payload=json.dumps({'state': state}).encode())
            on_message(None, db, msg)
            self.assertEqual(db.execute(query).fetchone(), (state.upper(),))
        self.assertEqual(db.execute('SELECT count(*) FROM device_health').fetchone(), (0,))
