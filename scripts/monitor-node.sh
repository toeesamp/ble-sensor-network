#!/bin/sh
# Show the node's serial output without changing anything on it.
set -e
cd "$(dirname "$0")/.."

PORT="${NODE_PORT:-/dev/ttyUSB0}"

if [ ! -e "$PORT" ]; then
    echo "Port $PORT not found. Attach the board to WSL in PowerShell, for example:"
    echo "  usbipd.exe attach --wsl --busid 7-4"
    echo "(usbipd.exe list shows the board's current busid.)"
    echo "Waiting for the port..."
    while [ ! -e "$PORT" ]; do
        sleep 1
    done
fi

echo "Node output (exit with Ctrl+]):"
uv run mpremote connect "$PORT" repl
