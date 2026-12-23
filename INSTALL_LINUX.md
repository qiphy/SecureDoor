# Install SecureDoor on Linux

Use this guide for **64-bit Raspberry Pi OS Bookworm or newer, Debian 12+ or Ubuntu 24.04+** with Bash and sudo access. The local demo needs no RFID hardware or MQTT broker. Live logging needs the team's TLS broker.

The [ESP32 wiring and MQTT plan](docs/integration.md) assigns the sensors and actuators to the door controller. These commands install the monitoring software on the Linux host.

## 1. Prepare the project

Copy the SecureDoor source folder to `~/SecureDoor` on Linux. Include `database/`, `dashboard/`, `provisioning/`, `tests/`, `requirements.txt` and `grafana.sh`. Leave behind the Mac's `.venv/` and `.local/` directories. Linux will create its own environment, databases and dashboard password.

Run each section in order. Stop if a command fails. In every new terminal, start with `cd ~/SecureDoor`.

```bash
cd ~/SecureDoor
dpkg --print-architecture
sudo apt-get update
sudo apt-get install -y ca-certificates curl unzip openssl sqlite3 python3 python3-venv python3-pip
python3 --version
```

Check for `arm64` on the Pi or `amd64` on a typical Intel or AMD PC. Use Python 3.10 or newer.

## 2. Install Python dependencies and create both databases

Run the project as your normal user. Only the package installation steps need sudo.

```bash
umask 077
mkdir -p .local/plugins
chmod 700 .local
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m database.init_db
.venv/bin/python -m database.test_data
.venv/bin/python -m unittest -v
sqlite3 -readonly .local/demo.db 'SELECT access_result, count(*) FROM access_logs GROUP BY access_result;'
```

Expect five passing tests. A fresh demo has 1 blocked, 5 denied and 2 granted scans. Each simulation adds another eight scans. The live database `.local/securedoor.db` stays separate.

## 3. Install Grafana OSS and the SQLite plugin

For a fresh system, add the [official Grafana APT repository](https://grafana.com/docs/grafana/latest/setup-grafana/installation/debian/). If the stable repository is already configured, skip to the second command block.

```bash
sudo install -d -m 0755 /etc/apt/keyrings
curl -fsSL https://apt.grafana.com/gpg-full.key -o .local/grafana.asc
sudo install -m 0644 .local/grafana.asc /etc/apt/keyrings/grafana.asc
echo 'deb [signed-by=/etc/apt/keyrings/grafana.asc] https://apt.grafana.com stable main' | sudo tee /etc/apt/sources.list.d/grafana.list >/dev/null
sudo chmod 644 /etc/apt/sources.list.d/grafana.list
```

Install Grafana and extract the [SQLite plugin](https://grafana.com/grafana/plugins/frser-sqlite-datasource/) into the directory used by the project launcher.

```bash
sudo apt-get update
sudo apt-get install -y grafana
grafana --version
ls /usr/share/grafana/conf/defaults.ini
curl -fL https://grafana.com/api/plugins/frser-sqlite-datasource/versions/4.1.3/download -o .local/plugin.zip
unzip -qo .local/plugin.zip -d .local/plugins
ls -l ".local/plugins/frser-sqlite-datasource/gpx_sqlite-datasource_linux_$(dpkg --print-architecture)"
```

Use the project launcher below. It configures its own Grafana instance, SQLite data source and dashboard. You can leave the system Grafana service stopped.

## 4. Start the demo

**Terminal 1** — Supply the Linux Grafana directory each time you run the launcher. This bypasses its macOS Homebrew default.

```bash
cd ~/SecureDoor
GRAFANA_HOME=/usr/share/grafana sh ./grafana.sh
```

**Terminal 2** — Check the server and read the initial password privately.

```bash
cd ~/SecureDoor
curl -fsS http://127.0.0.1:3300/api/health
cat .local/admin-password
```

Open [SecureDoor](http://127.0.0.1:3300/d/securedoor/securedoor) and sign in as `admin`. For a headless Pi, run the following command **on your laptop**, replacing the SSH username and hostname. Keep the tunnel open and use the same dashboard link on the laptop.

```bash
ssh -N -L 3300:127.0.0.1:3300 your_user@raspberrypi.local
```

Start the simulation in Terminal 2 on Linux.

```bash
.venv/bin/python -m database.test_data --paced
```

Watch the five denials, lockout, blocked scan and recovery. The dashboard refreshes every five seconds. OFFLINE is expected 60 seconds after the simulator stops sending heartbeats. Widen the 15-minute time range to see older records.

## 5. Optional local MQTT test

This test requires Mosquitto and its password utility. Installing the broker package may start a system service. The test itself launches a separate temporary loopback broker and removes its test credentials and database when finished.

```bash
sudo apt-get install -y mosquitto
.venv/bin/python -m tests.tls_demo
```

Look for PASS after the broker restart. This test does not configure the team's live broker.

## 6. Switch to live logging

Stop the demo launcher with **Ctrl+C**. Confirm the [MQTT contract and broker details](docs/integration.md) with the team. In Terminal 1, replace the example values and enter your password at the hidden prompt.

```bash
cd ~/SecureDoor
export MQTT_HOST='broker.example.org'
export MQTT_PORT=8883
export MQTT_USER='securedoor-logger'
export MQTT_CA='/absolute/path/to/ca.pem'
read -rsp 'MQTT password: ' MQTT_PASSWORD
echo
MQTT_PASSWORD="$MQTT_PASSWORD" .venv/bin/python -m database.mqtt_logger
unset MQTT_PASSWORD
```

Wait for `Subscribed`. In Terminal 2, start Grafana with the live database.

```bash
cd ~/SecureDoor
GRAFANA_HOME=/usr/share/grafana SECUREDOOR_DB="$PWD/.local/securedoor.db" sh ./grafana.sh
```

Use the same dashboard URL. The dashboard filters events for `door01`. After a real scan, verify the record in a third Linux terminal.

```bash
cd ~/SecureDoor
sqlite3 -readonly -header .local/securedoor.db < database/queries.sql
```

## 7. Stop or restart

Press **Ctrl+C** in the terminals running Grafana, the simulator, the logger and any SSH tunnel. Data remains on disk. Repeat step 4 for the demo or step 6 for live logging after a reboot.

If port 3300 is busy, run `ss -ltnp 'sport = :3300'` on the affected machine. If you see a Homebrew error, repeat the launcher command with `GRAFANA_HOME=/usr/share/grafana`. If panels show a missing plugin, check the Linux executable in step 3 and restart the project launcher.

### Pi with the door-01 firmware

Run `.venv/bin/python -m database.init_db` to add the presence table to an existing live database. For an existing demo database add `--db .local/demo.db`. Set `MQTT_DOOR01_PRESENCE=1` in the logger environment to subscribe to `door/01/status`. The dashboard uses the last reported online/offline state for door01 when present, otherwise it uses the 60-second heartbeat. A retained state can go stale if the broker or logger goes down. Access and lock events still require the standard integration contract.

For a broker on the Pi already serving plain MQTT, the logger accepts `MQTT_LOCAL_PLAINTEXT=1` only with `MQTT_HOST=127.0.0.1` and defaults to port 1883. Keep MQTT_USER and MQTT_PASSWORD configured. This leaves the device-to-broker connection unchanged. TLS remains the default for other installations.
