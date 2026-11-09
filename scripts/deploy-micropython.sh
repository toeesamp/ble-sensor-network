#!/bin/sh
# Copy the MicroPython firmware to the node, restart it and show its output.
#
# The modules are precompiled to bytecode (.mpy), so the node does not compile
# them on every wake; boot.py and main.py always run from source.
# PRECOMPILE=0 copies the modules as source (.py) instead.
#
# Every write to the node's filesystem slows down later file lookups, and so
# every import on every wake: deleting the most, overwriting a changed file
# less (unchanged files are skipped). So only a module's other variant is
# deleted, when switching between .py and .mpy, and everything else is
# overwritten. This script is for development: before measuring, start from a
# fresh filesystem with scripts/flash-micropython.sh.
set -e
cd "$(dirname "$0")/.."

PORT="${NODE_PORT:-/dev/ttyUSB0}"
PRECOMPILE="${PRECOMPILE:-1}"

BUILD="$(mktemp -d)"
trap 'rm -rf "$BUILD"' EXIT
# The other variant of each module, as a Python tuple for the node.
STALE=""
for file in node-micropython/*.py; do
    name="$(basename "$file")"
    case "$name" in
    boot.py | main.py)
        cp "$file" "$BUILD/"
        ;;
    *)
        if [ "$PRECOMPILE" = 1 ]; then
            uv run mpy-cross -s "$name" -o "$BUILD/${name%.py}.mpy" "$file"
            STALE="$STALE\"$name\", "
        else
            cp "$file" "$BUILD/"
            STALE="$STALE\"${name%.py}.mpy\", "
        fi
        ;;
    esac
done
if [ "$PRECOMPILE" = 1 ]; then
    echo "Precompiled the modules: $(cd "$BUILD" && echo *)"
else
    echo "Copying the modules as source: $(cd "$BUILD" && echo *)"
fi

# A name that does not exist is skipped without writing anything.
REMOVE_STALE="
import os
for f in ($STALE):
    try:
        os.remove(f)
        print('Deleted the other variant:', f, '(measure only after a fresh flash)')
    except OSError:
        pass
"

if [ ! -e "$PORT" ]; then
    echo "Port $PORT not found. Attach the board to WSL in PowerShell, for example:"
    echo "  usbipd.exe attach --wsl --busid 8-4"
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
until uv run mpremote connect "$PORT" exec "$REMOVE_STALE" + cp "$BUILD"/* :; do
    echo "  no answer yet, retrying..."
    sleep 1
done
echo "Copied the firmware files."

echo "Restarting the node..."
uv run mpremote connect "$PORT" reset

echo "Node output (exit with Ctrl+]):"
uv run mpremote connect "$PORT" repl
