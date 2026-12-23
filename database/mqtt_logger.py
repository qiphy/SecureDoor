import json
import logging
import os
import ssl

import paho.mqtt.client as mqtt

from . import sensors
from .database import Invalid, ingest
from .init_db import connect, DEFAULT


def on_connect(client, db, flags, reason, properties):
    if reason.is_failure:
        logging.error('Broker rejected connection %s', reason)
        return
    topics = [('securedoor/+/' + topic, 1) for topic in ('access','status','security','heartbeat')]
    if os.getenv('MQTT_DOOR01_PRESENCE') == '1':
        topics.extend(('door/01/' + suffix, 1) for suffix in ('status','heartbeat','reed'))
    if client.subscribe(topics)[0] != mqtt.MQTT_ERR_SUCCESS:
        raise RuntimeError('Subscription failed')


def on_subscribe(client, db, mid, reasons, properties):
    if any(code.value != 1 for code in reasons):
        raise RuntimeError('Broker did not grant all QoS 1 subscriptions')
    logging.info('Subscribed')


def on_message(client, db, msg):
    try:
        if msg.topic == 'door/01/status' and os.getenv('MQTT_DOOR01_PRESENCE') == '1':
            # This device uses retained availability and a last will.
            if len(msg.payload) > 128:
                raise Invalid
            try:
                data = json.loads(msg.payload)
            except ValueError:
                raise Invalid from None
            if data not in ({'state': 'online'}, {'state': 'offline'}):
                raise Invalid
            with db:
                db.execute("""INSERT OR REPLACE INTO mqtt_presence VALUES
                              ('door01', ?, strftime('%Y-%m-%dT%H:%M:%fZ','now'))""",
                           (data['state'].upper(),))
        else:
            if msg.retain:
                raise Invalid
            if msg.topic in ('door/01/heartbeat', 'door/01/reed') and os.getenv('MQTT_DOOR01_PRESENCE') == '1':
                sensors.record(db, msg.topic, msg.payload)
            else:
                ingest(db, msg.topic, msg.payload)
    except Invalid:
        logging.warning('Discarded invalid or retained message')
    # A database exception escapes before ACK so the persistent session can retry.
    if msg.qos and client.ack(msg.mid, msg.qos) != mqtt.MQTT_ERR_SUCCESS:
        raise RuntimeError('Acknowledgement failed')


def main():
    logging.basicConfig(level=logging.INFO)
    env = os.environ
    db = connect(env.get('SECUREDOOR_DB', DEFAULT))
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, env.get('MQTT_CLIENT_ID','securedoor-logger'),
                         clean_session=False, userdata=db, manual_ack=True)
    client.username_pw_set(env['MQTT_USER'],env['MQTT_PASSWORD'])
    host = env['MQTT_HOST']
    if env.get('MQTT_LOCAL_PLAINTEXT') == '1':
        if host != '127.0.0.1':
            raise ValueError('Local plaintext MQTT requires 127.0.0.1')
        port = int(env.get('MQTT_PORT', '1883'))
    else:
        client.tls_set_context(ssl.create_default_context(cafile=env['MQTT_CA']))
        port = int(env.get('MQTT_PORT', '8883'))
    client.on_connect = on_connect
    client.on_subscribe = on_subscribe
    client.on_message = on_message
    client.reconnect_delay_set(1,30)
    client.enable_logger()
    client.connect_async(host, port, keepalive=30)
    try:
        client.loop_forever(retry_first_connection=True)
    finally:
        client.disconnect()
        db.close()


if __name__ == '__main__':
    main()
