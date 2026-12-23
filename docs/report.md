# SecureDoor data collection and monitoring

NET3054 · Oh Kuan Qi · Local evaluation, 23 December 2026

## Storage and relationships

SQLite stores each access attempt as a separate row. A single logger writes events, while Grafana reads the same file through a read-only connection. Write-ahead logging allows the dashboard to read during collection. This design keeps the prototype on one host without a separate database server. It depends on local disk availability and backups.

```mermaid
erDiagram
    users o|--o{ access_logs : identifies
    users {
        INTEGER user_id PK
        TEXT username
        TEXT rfid_hash UK
        TEXT role
        INTEGER is_active
        TEXT created_at
    }
    access_logs {
        INTEGER log_id PK
        TEXT event_id UK
        TEXT timestamp
        TEXT device_id
        INTEGER user_id FK
        TEXT rfid_hash
        TEXT access_result
        INTEGER failed_attempts
        INTEGER response_time_ms
    }
    door_status {
        INTEGER status_id PK
        TEXT event_id UK
        TEXT timestamp
        TEXT device_id
        TEXT door_state
        TEXT lock_state
    }
    security_events {
        TEXT event_id PK
        TEXT timestamp
        TEXT device_id
        TEXT event_type
        TEXT severity
        TEXT description
    }
    device_health {
        TEXT device_id PK
        TEXT event_id UK
        TEXT timestamp
    }
```

The optional foreign key links a recognised card to its user. Unknown cards retain a null user ID. Independent event streams share a device identifier and UTC timestamps. A missing heartbeat cannot prevent a scan from being recorded. Device health stores only the most recent heartbeat. Sensor and lock fields are independent so a closed door can be unlocked.

## Collection and protection

The Python subscriber verifies the broker certificate, subscribes to four topics at QoS 1 and checks that the payload matches the topic. It rejects invalid records, logs a warning without the payload and uses bound SQL parameters. Unique event IDs within each audit table prevent replay from inflating counts. Valid messages are acknowledged after commit. The database is owner-only on the development Mac. Credentials and live records stay outside the shared source files. The local audit store is editable by its owner and provides no independent tamper evidence.

## Dashboard and results

Grafana 13.4.0 with SQLite plugin 4.1.3 refreshed 16 panels every five seconds. The top row shows last known states and heartbeat freshness independently of the selected period. Counts, charts and histories follow the time picker. A missing heartbeat changes the display after 60 seconds. A stale lock state cannot establish physical security. The dashboard displays incidents without sending external notifications.

| Local check | Observed result |
|---|---|
| One synthetic run | 8 scans, 2 granted, 5 denied, 1 blocked and 1 lockout |
| Simulated timings | Mean 282.5 ms, maximum 330 ms, 0 above 2,000 ms |
| Sensor history | 6 snapshots with 2 physical-state changes after excluding lock-only updates |
| Duplicate delivery | Replaying all 17 updates left 8 scans, 6 snapshots, 2 incidents and 1 health row |
| Broker outage | Local Mosquitto negotiated TLS 1.3. The logger resubscribed after restart and stored a ninth scan |
| Persistence | Closing and reopening SQLite preserved the records. Integrity check returned ok |

The simulator supplies both decisions and durations. These measurements validate ingestion and display. Physical response time, sensor accuracy and lockout enforcement remain unmeasured.

[Online dashboard](demo-online.png) · [Active lockout during a second run](demo-lockout.png) · [Expired heartbeat](demo-offline.png)

## Physical evaluation plan

Record test times in UTC and use [evaluation SQL](../database/queries.sql) to reconcile records with independent observations. Capture the selected range and device in each screenshot.

| Trial | Evidence to collect | Acceptance check |
|---|---|---|
| Authentication | Measure detection to decision with a monotonic clock on the controller. Record event IDs and compare with logged milliseconds | Each attempt at most 2,000 ms. Report count, maximum and exceptions |
| Door sensor | Start closed. Independently note each opening and closing. Match logged transitions and dashboard history by direction and time | Matched transitions divided by observed transitions equals 100%. Report missed and extra events separately |
| Lockout | Verify a grant resets the counter, then make five consecutive invalid scans. Try a valid card while locked out and after expiry | First four denials permit another check. Fifth triggers lockout. Valid scan stays blocked until expiry, then succeeds |
| Network and storage | Interrupt communication on the approved prototype. Check the lock, reconnect, reconcile IDs, restart the Pi and compare records | Door stays secure. Document any missing, duplicated or reordered events and verify persistence |

Add real results, the agreed lockout duration, hardware details and redacted screenshots before submission.
