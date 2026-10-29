#!/bin/sh
# Copy the MicroPython firmware to the node, restart it and show its output.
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

echo "Waiting for the node to answer. To make it answer right away, put it in"
echo "maintenance mode: hold the GPIO39 button, press and release RST, and"
echo "release GPIO39 after about a second."

# A sleeping node does not answer; mpremote gives up after about 10 s, so retry.
until uv run mpremote connect "$PORT" cp node-micropython/*.py :; do
    echo "  no answer yet, retrying..."
    sleep 1
done
echo "Copied the firmware files."

echo "Restarting the node..."
uv run mpremote connect "$PORT" reset

echo "Node output (exit with Ctrl+]):"
uv run mpremote connect "$PORT" repl
