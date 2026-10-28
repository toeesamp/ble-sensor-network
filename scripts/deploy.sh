#!/bin/sh
# Copy the integration to Home Assistant, restart it and show the integration's log lines.
set -e
cd "$(dirname "$0")/.."

HOST="${HA_HOST:-root@192.168.0.105}"
DEST=/config/custom_components

# Run a command in the background and count the seconds until it finishes.
with_timer() {
    "$@" </dev/null &
    pid=$!
    seconds=0
    while kill -0 "$pid" 2>/dev/null; do
        printf '\r  %ds' "$seconds"
        sleep 1
        seconds=$((seconds + 1))
    done
    echo
    wait "$pid"
}

echo "Removing the old version on $HOST..."
ssh "$HOST" "rm -rf $DEST/ble_sensor_network && mkdir -p $DEST"

echo "Copying the integration..."
scp -r custom_components/ble_sensor_network "$HOST:$DEST/"

echo "Restarting Home Assistant (takes about a minute)..."
with_timer ssh "$HOST" "ha core restart"

echo "Log lines for the integration:"
ssh "$HOST" "ha core logs" | grep -i ble_sensor_network || true
