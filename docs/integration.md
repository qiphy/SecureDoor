# Proposed publisher contract

Kyle should confirm broker DNS, CA, ACLs, approved equipment and whether the demonstration requires two devices. Hany should confirm door01, send an initial state and publish both sensor and lock values on every change. Shan Jie owns authorisation, failure resets, identifier protection and lockout timing. The logger records decisions and never operates the servo.

Publish non-retained QoS 1 JSON objects up to 4096 bytes to `securedoor/door01/<suffix>`. Use the same event ID on retries, unique within each topic category across all doors. Use random UUIDs without card data. Device IDs and event IDs accept letters, digits, underscores and hyphens up to 40 and 100 characters respectively. Synchronise clocks, use UTC ending in Z with optional 1–6 fractional digits and avoid equal timestamps for successive changes. Events over 30 seconds ahead are rejected.

Every object needs event_id, device_id and timestamp plus exactly the fields below. Extra fields and duplicate keys are rejected. The logger derives security descriptions locally.

| Suffix | Additional fields |
|---|---|
| access | rfid_hash (64 lowercase hex), access_result (GRANTED, DENIED, BLOCKED), failed_attempts and response_time_ms (nonnegative integers) |
| status | door_state (OPEN, CLOSED), lock_state (LOCKED, UNLOCKED) |
| security | severity (LOW, MEDIUM, HIGH), event_type (LOCKOUT_STARTED, LOCKOUT_ENDED, DOOR_LEFT_OPEN, DEVICE_OFFLINE, DEVICE_ONLINE) |
| heartbeat | None. Send every 20 seconds. Only the newest timestamp is kept. |

Example synthetic access event

```json
{"event_id":"door01-event-0001","device_id":"door01","timestamp":"2026-12-23T09:00:01Z","rfid_hash":"1111111111111111111111111111111111111111111111111111111111111111","access_result":"GRANTED","failed_attempts":0,"response_time_ms":320}
```

Agree a keyed pseudonym such as HMAC-SHA-256 with Shan Jie before enrolment. Keep the key on the authentication side. Format checks cannot establish how a token was generated. Never publish raw UIDs. Use a separate logger account with read-only subscriptions and limit publishers to their own device. Start and end incidents must both be sent. On reconnect reconcile state and replay buffered events with original IDs. Broker persistence and publisher buffering require team testing.

## Live setup

1. Run `.venv/bin/python -m database.init_db --register "Name" --role Resident` per approved user. Enter the protected token at the hidden prompt. Roles are Admin, Resident and Employee. Deactivate records with is_active=0 and coordinate revocation with authentication. Existing logs retain their original user association.
2. Supply MQTT_HOST, MQTT_CA (trusted CA file path), MQTT_USER and MQTT_PASSWORD via private process environment. MQTT_PORT defaults to 8883. Set a stable unique MQTT_CLIENT_ID for each logger. Run `.venv/bin/python -m database.mqtt_logger`. Monitor for Subscribed and configure a supervisor to restart after storage failures. Ensure a single logger per client ID.
3. Stop the demo Grafana process before running `SECUREDOOR_DB="$PWD/.local/securedoor.db" ./grafana.sh`. The dashboard filters door01. Use a viewer account for demonstrations. The local launcher runs as the current user with SQLite query-only mode. On deployment use a separate restricted Grafana account with read access to the database and required WAL sidecars. Verify filesystem permissions and query access. Anyone with data-source query rights may see underlying user data.
4. Back up live data to a private location with SQLite's online backup API. Keep secrets, databases, backups and identifiable screenshots out of version control.
