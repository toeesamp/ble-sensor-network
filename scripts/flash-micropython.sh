#!/bin/sh
# Erase the node, flash MicroPython, install aioble and deploy the firmware.
#
# Usage: scripts/flash-micropython.sh [path/to/firmware.bin]
# Without a path, flashes ~/firmware/ESP32_GENERIC-20260824-v1.29.0.bin.
#
# FLASH_BAUD sets the write speed (default 921600; use 460800 if writing
# fails). PRECOMPILE=0 is passed on to deploy-micropython.sh.
set -e
cd "$(dirname "$0")/.."

PORT="${NODE_PORT:-/dev/ttyUSB0}"
BAUD="${FLASH_BAUD:-921600}"
FIRMWARE="${1:-$HOME/firmware/ESP32_GENERIC-20260824-v1.29.0.bin}"

if [ -z "$FIRMWARE" ] || [ ! -f "$FIRMWARE" ]; then
    echo "Usage: $0 path/to/micropython-firmware.bin"
    echo "(the ESP32_GENERIC build of the MicroPython version in pyproject.toml)"
    exit 1
fi

if [ ! -e "$PORT" ]; then
    echo "Port $PORT not found. Attach the board to WSL in PowerShell, for example:"
    echo "  usbipd.exe attach --wsl --busid 8-4"
    echo "(usbipd.exe list shows the board's current busid.)"
    exit 1
fi

echo "Erasing the flash..."
uv run esptool --port "$PORT" erase-flash

echo "Writing $FIRMWARE..."
uv run esptool --port "$PORT" --baud "$BAUD" write-flash 0x1000 "$FIRMWARE"

# The erase removed the libraries too. On its first start MicroPython creates
# its filesystem and does not answer for a few seconds, so retry.
echo "Installing aioble..."
tries=1
until uv run mpremote connect "$PORT" mip install aioble; do
    if [ "$tries" -ge 5 ]; then
        echo "Could not install aioble."
        exit 1
    fi
    tries=$((tries + 1))
    echo "  not ready yet, retrying..."
    sleep 1
done

NODE_PORT="$PORT" scripts/deploy-micropython.sh
