# SecureDoor | NET3054

[Linux installation and startup guide](INSTALL_LINUX.md) · Raspberry Pi OS, Debian and Ubuntu

Oh Kuan Qi · Database and Cloud Lead · Due 5 January 2027

[Task list](TASKS.md) · [Report and ERD](docs/report.md) · [Integration contract](docs/integration.md) · [Dashboard JSON](dashboard/securedoor_dashboard.json)

## Run the demonstration on this Mac

From the project folder, start Grafana if it is stopped.

```sh
./grafana.sh
```

Open [SecureDoor](http://127.0.0.1:3300/d/securedoor/securedoor) and sign in as `admin`. Read the random local password with `cat .local/admin-password`. Keep this file private. In a second terminal run

```sh
.venv/bin/python -m database.test_data --paced
```

Watch the door open and close, five denials, ACTIVE lockout, a blocked card and recovery. The 5-second refresh can skip brief states. The history tables retain them. Each run appends eight scans to **demo.db**. Omit `--paced` for an instant sample. The simulator writes through the same validator directly. It deliberately stops sending heartbeats after the run. OFFLINE after 60 seconds is expected. Widen the default 15-minute window to see older scans. Use Ctrl+C in the server terminal to stop Grafana.

![Grafana showing simulated data](docs/demo-online.png)

## Reproduce the setup on a fresh Mac

With Python 3.10+, Homebrew and OpenSSL 3 available, run from the project root

```sh
brew install grafana mosquitto
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m database.init_db
.venv/bin/python -m database.test_data
mkdir -p .local/plugins
curl -fsSL https://grafana.com/api/plugins/frser-sqlite-datasource/versions/4.1.3/download -o .local/plugin.zip
unzip -qo .local/plugin.zip -d .local/plugins
./grafana.sh
```

The launcher uses a private Grafana data directory and binds to loopback only. The [SQLite plugin](https://grafana.com/grafana/plugins/frser-sqlite-datasource/) archive tested here includes Linux ARM and ARM64 executables. On the Pi install compatible Grafana and set GRAFANA_HOME to its directory containing conf/defaults.ini. Confirm plugin loading and access on the actual OS.

## Verify

```sh
.venv/bin/python -m unittest -v
.venv/bin/python -m tests.tls_demo
sqlite3 -readonly -header .local/demo.db < database/queries.sql
```

The TLS test starts a disposable Mosquitto listener on a random loopback port and cleans up after itself. It uses a temporary certificate and test account. The production logger defaults to port 8883. See [integration](docs/integration.md) before collecting live events.
