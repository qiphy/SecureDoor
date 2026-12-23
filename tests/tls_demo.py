"""Temporary loopback broker and database. Requires Mosquitto and OpenSSL 3."""
import os
from pathlib import Path
import secrets
import socket
import sqlite3
import ssl
import subprocess as sp
import sys
import tempfile
import time
from contextlib import ExitStack

import paho.mqtt.publish as publish

from database.test_data import events


def stop(proc):
    if proc.poll() is None:
        proc.terminate()
        proc.wait(timeout=5)


def main():
    with tempfile.TemporaryDirectory() as folder, ExitStack() as stack:
        root = Path(folder)
        db = root / 'test.db'
        password = secrets.token_hex(24)
        with socket.socket() as sock:
            sock.bind(('127.0.0.1',0))
            port = sock.getsockname()[1]
        sp.run(['openssl','req','-new','-x509','-newkey','rsa:2048','-nodes','-days','1',
                '-subj','/CN=localhost','-addext','subjectAltName=IP:127.0.0.1',
                '-keyout','key.pem','-out','cert.pem'], cwd=root,check=True,stderr=sp.DEVNULL)
        sp.run(['mosquitto_passwd','-c','-b','passwd','test',password],cwd=root,check=True)
        (root/'broker.conf').write_text(f"""listener {port} 127.0.0.1
allow_anonymous false
password_file passwd
certfile cert.pem
keyfile key.pem
""")
        def start():
            proc = sp.Popen(['mosquitto','-c','broker.conf'],cwd=root)
            stack.callback(stop,proc)
            return proc

        broker = start()
        log = stack.enter_context(open(root/'logger.log','w+'))
        env = dict(os.environ, MQTT_HOST='127.0.0.1', MQTT_PORT=str(port), MQTT_USER='test',
                   MQTT_PASSWORD=password, MQTT_CA=str(root/'cert.pem'), SECUREDOOR_DB=str(db))
        logger = sp.Popen([sys.executable,'-m','database.mqtt_logger'],env=env,stderr=log)
        stack.callback(stop,logger)

        def wait(check):
            for _ in range(150):
                if broker.poll() is not None or logger.poll() is not None:
                    break
                if check():
                    return
                time.sleep(.1)
            raise RuntimeError((root/'logger.log').read_text())

        def send(items):
            publish.multiple([(t,p,1,False) for t,p in items], hostname='127.0.0.1',port=port,
                             auth=dict(username='test',password=password),
                             tls=ssl.create_default_context(cafile=str(root/'cert.pem')))

        wait(lambda: 'Subscribed' in (root/'logger.log').read_text())
        items = list(events())
        send(items + items + [(items[0][0],b'{}')])
        wait(lambda: 'Discarded' in (root/'logger.log').read_text())
        conn = sqlite3.connect(db)
        stack.callback(conn.close)
        def counts():
            return [conn.execute('SELECT count(*) FROM '+table).fetchone()[0]
                    for table in ['access_logs','door_status','security_events','device_health']]
        assert counts() == [8,6,2,1], counts()
        stop(broker)
        time.sleep(.5)
        broker = start()
        wait(lambda: (root/'logger.log').read_text().count('Subscribed') >= 2)
        send([next(events())])
        wait(lambda: counts() == [9,6,2,1])
        print('PASS TLS, replay, malformed message, broker restart and new scan')


if __name__ == '__main__':
    main()
