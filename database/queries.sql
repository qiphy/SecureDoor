-- All-time audit for door01. Compare counts before and after a test run.
SELECT count(*) AS scans,
       count(*) FILTER (WHERE access_result='GRANTED') AS granted,
       count(*) FILTER (WHERE access_result='DENIED') AS denied,
       count(*) FILTER (WHERE access_result='BLOCKED') AS blocked,
       round(avg(response_time_ms),2) AS mean_ms, max(response_time_ms) AS worst_ms,
       count(*) FILTER (WHERE response_time_ms>2000) AS over_target
FROM access_logs WHERE device_id='door01';

SELECT timestamp,event_id,response_time_ms FROM access_logs
WHERE device_id='door01' AND response_time_ms>2000 ORDER BY timestamp;

SELECT timestamp,door_state,lock_state FROM door_status WHERE device_id='door01'
ORDER BY timestamp DESC,status_id DESC LIMIT 1;

-- Exclude initial snapshot and lock-only updates from physical transition count.
WITH states AS (
 SELECT timestamp,event_id,door_state,
        lag(door_state) OVER (ORDER BY timestamp,status_id) AS previous
 FROM door_status WHERE device_id='door01'
)
SELECT timestamp,event_id,previous,door_state FROM states
WHERE previous<>door_state ORDER BY timestamp;

SELECT a.timestamp,coalesce(u.username,'Unknown') AS username,
       a.access_result,a.failed_attempts,a.response_time_ms
FROM access_logs a LEFT JOIN users u USING(user_id)
WHERE device_id='door01' ORDER BY timestamp DESC,log_id DESC LIMIT 20;

-- Align the fifth denial with the controller's reported lockout and recovery.
SELECT timestamp,event_id,access_result AS event,failed_attempts FROM access_logs WHERE device_id='door01'
UNION ALL
SELECT timestamp,event_id,event_type,NULL FROM security_events WHERE device_id='door01'
ORDER BY timestamp;
