#!/bin/sh
# Copy the MicroPython firmware to the node, restart it and show its output.
#
# The modules are precompiled to bytecode (.mpy), so the node does not compile
# them on every wake; boot.py and main.py always run from source.
# PRECOMPILE=0 copies the modules as source (.py) instead.
set -e
cd "$(dirname "$0")/.."

PORT="${NODE_PORT:-/dev/ttyUSB0}"
PRECOMPILE="${PRECOMPILE:-1}"

BUILD="$(mktemp -d)"
trap 'rm -rf "$BUILD"' EXIT
for file in node-micropython/*.py; do
    name="$(basename "$file")"
    case "$name" in
    boot.py | main.py)
        cp "$file" "$BUILD/"
        ;;
    *)
        if [ "$PRECOMPILE" = 1 ]; then
            uv run mpy-cross -s "$name" -o "$BUILD/${name%.py}.mpy" "$file"
        else
            cp "$file" "$BUILD/"
        fi
        ;;
    esac
done
if [ "$PRECOMPILE" = 1 ]; then
    echo "Precompiled the modules: $(cd "$BUILD" && echo *)"
else
    echo "Copying the modules as source: $(cd "$BUILD" && echo *)"
fi

# Removes the old firmware files from the node's root folder first: a
# leftover module.py would be imported instead of module.mpy. lib/ (aioble)
# is kept.
REMOVE_OLD='
import os
for f in os.listdir():
    if f.endswith(".py") or f.endswith(".mpy"):
        os.remove(f)
'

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
until uv run mpremote connect "$PORT" exec "$REMOVE_OLD" + cp "$BUILD"/* :; do
    echo "  no answer yet, retrying..."
    sleep 1
done
echo "Copied the firmware files."

echo "Restarting the node..."
uv run mpremote connect "$PORT" reset

echo "Node output (exit with Ctrl+]):"
uv run mpremote connect "$PORT" repl
