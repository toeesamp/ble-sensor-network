#!/bin/sh
# Copy the MicroPython firmware to the node, restart it and show its output.
set -e
cd "$(dirname "$0")/.."

PORT="${NODE_PORT:-/dev/ttyUSB0}"

echo "Waiting for the node to answer. To make it answer right away, put it in"
echo "maintenance mode: hold the GPIO39 button, press and release RST, and"
echo "release GPIO39 after about a second."

# A sleeping node does not answer; mpremote gives up after about 10 s, so retry.
until uv run mpremote connect "$PORT" cp node-micropython/main.py :main.py 2>/dev/null; do
    echo "  no answer yet, retrying..."
done
echo "Copied main.py."

echo "Restarting the node..."
uv run mpremote connect "$PORT" reset

echo "Node output (exit with Ctrl+]):"
uv run mpremote connect "$PORT" repl
