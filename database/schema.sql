PRAGMA journal_mode=WAL;
BEGIN;
CREATE TABLE IF NOT EXISTS users (
 user_id INTEGER PRIMARY KEY,
 username TEXT NOT NULL CHECK(length(trim(username))>0),
 rfid_hash TEXT UNIQUE NOT NULL CHECK(length(rfid_hash)=64 AND rfid_hash NOT GLOB '*[^0-9a-f]*'),
 role TEXT NOT NULL CHECK(role IN ('Admin','Resident','Employee')),
 is_active INTEGER NOT NULL DEFAULT 1 CHECK(is_active IN (0,1)),
 created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
);
CREATE TABLE IF NOT EXISTS access_logs (
 log_id INTEGER PRIMARY KEY,
 event_id TEXT NOT NULL UNIQUE,
 timestamp TEXT NOT NULL,
 device_id TEXT NOT NULL,
 user_id INTEGER REFERENCES users(user_id),
 rfid_hash TEXT NOT NULL CHECK(length(rfid_hash)=64 AND rfid_hash NOT GLOB '*[^0-9a-f]*'),
 access_result TEXT NOT NULL CHECK(access_result IN ('GRANTED','DENIED','BLOCKED')),
 failed_attempts INTEGER NOT NULL CHECK(failed_attempts>=0),
 response_time_ms INTEGER NOT NULL CHECK(response_time_ms>=0)
);
CREATE TABLE IF NOT EXISTS door_status (
 status_id INTEGER PRIMARY KEY,
 event_id TEXT NOT NULL UNIQUE,
 timestamp TEXT NOT NULL,
 device_id TEXT NOT NULL,
 door_state TEXT NOT NULL CHECK(door_state IN ('OPEN','CLOSED')),
 lock_state TEXT NOT NULL CHECK(lock_state IN ('LOCKED','UNLOCKED'))
);
CREATE TABLE IF NOT EXISTS security_events (
 event_id TEXT PRIMARY KEY NOT NULL,
 timestamp TEXT NOT NULL,
 device_id TEXT NOT NULL,
 event_type TEXT NOT NULL,
 severity TEXT NOT NULL CHECK(severity IN ('LOW','MEDIUM','HIGH')),
 description TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS device_health (
 device_id TEXT PRIMARY KEY NOT NULL,
 event_id TEXT NOT NULL UNIQUE,
 timestamp TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS scans ON access_logs(device_id,timestamp);
CREATE INDEX IF NOT EXISTS states ON door_status(device_id,timestamp);
CREATE INDEX IF NOT EXISTS incidents ON security_events(device_id,timestamp);
CREATE TABLE IF NOT EXISTS mqtt_presence (
 device_id TEXT PRIMARY KEY NOT NULL,
 state TEXT NOT NULL CHECK(state IN ('ONLINE','OFFLINE')),
 received_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS reed_events (
 event_id TEXT PRIMARY KEY NOT NULL,
 timestamp TEXT NOT NULL,
 device_id TEXT NOT NULL,
 door_state TEXT NOT NULL CHECK(door_state IN ('OPEN','CLOSED')),
 forced INTEGER NOT NULL CHECK(forced IN (0,1))
);
CREATE INDEX IF NOT EXISTS reed_times ON reed_events(device_id,timestamp);
CREATE TABLE IF NOT EXISTS door_heartbeat (
 device_id TEXT PRIMARY KEY NOT NULL,
 timestamp TEXT NOT NULL,
 door_state TEXT NOT NULL,
 lock_state TEXT NOT NULL,
 active INTEGER NOT NULL CHECK(active IN (0,1))
);
CREATE VIEW IF NOT EXISTS sensor_history AS
 SELECT timestamp, device_id, door_state, lock_state, event_id, NULL AS forced FROM door_status
 UNION ALL
 SELECT timestamp, device_id, door_state, NULL, event_id, forced FROM reed_events;
CREATE TABLE IF NOT EXISTS access_policy_state (
 device_id TEXT PRIMARY KEY NOT NULL,
 failures INTEGER NOT NULL CHECK(failures BETWEEN 0 AND 5),
 locked_until REAL NOT NULL
);
COMMIT;
