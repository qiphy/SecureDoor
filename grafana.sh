#!/bin/sh
set -eu
cd "$(dirname "$0")"
umask 077
mkdir -p .local
export SECUREDOOR_DB="${SECUREDOOR_DB:-$PWD/.local/demo.db}"
test -f "$SECUREDOOR_DB" || { echo "Initialise the database first"; exit 1; }
export DASHBOARD_DIR="$PWD/dashboard"
export GF_PATHS_DATA="$PWD/.local/grafana" GF_PATHS_LOGS="$PWD/.local/logs"
export GF_PATHS_PLUGINS="$PWD/.local/plugins" GF_PATHS_PROVISIONING="$PWD/provisioning"
export GF_SERVER_HTTP_ADDR=127.0.0.1 GF_SERVER_HTTP_PORT=3300
export GF_ANALYTICS_REPORTING_ENABLED=false GF_PLUGINS_PREINSTALL_DISABLED=true
export GF_AUTH_ANONYMOUS_ENABLED=false GF_USERS_ALLOW_SIGN_UP=false
test -f .local/admin-password || openssl rand -hex 20 > .local/admin-password
export GF_SECURITY_ADMIN_PASSWORD="$(cat .local/admin-password)"
if [ -n "${GRAFANA_HOME:-}" ] && [ -x "$GRAFANA_HOME/bin/grafana" ]; then
    PATH="$GRAFANA_HOME/bin:$PATH"
fi
exec grafana server --homepath "${GRAFANA_HOME:-$(brew --prefix grafana)/share/grafana}"
