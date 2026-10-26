#!/bin/sh
# Copy the integration to Home Assistant, restart it and show the integration's log lines.
set -e
cd "$(dirname "$0")/.."

HOST="${HA_HOST:-root@192.168.0.105}"
DEST=/config/custom_components

ssh "$HOST" "rm -rf $DEST/ble_sensor_network && mkdir -p $DEST"
scp -r custom_components/ble_sensor_network "$HOST:$DEST/"
ssh "$HOST" "ha core restart"
ssh "$HOST" "ha core logs" | grep -i -e ble_sensor_network -e medcom || true
