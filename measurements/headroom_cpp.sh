#!/bin/sh
# Resource headroom of the C++ node: free flash and RAM during a wake.
#
# Flashes the t5_headroom build, which prints the heap at the same points of
# the wake as measurements/headroom_micropython.py, and saves the build's flash
# and RAM use and the prints of one whole wake to
# measurements/results/headroom-cpp-<date>.txt.
#
# The node is reset after the serial port is open, so the whole wake is read.
# A reset clears the RTC memory, so the wake always does a full refresh. Only a
# wake that connected to Home Assistant is accepted (the first connection after
# flashing may fail); otherwise the node is reset again, up to 3 times.
#
# Needs the board attached and the PPK2's VOUT disconnected. Afterwards, flash
# the firmware to be measured again.
set -e
cd "$(dirname "$0")/.."

PORT="${NODE_PORT:-/dev/ttyUSB0}"
OUT="measurements/results/headroom-cpp-$(date +%Y%m%d).txt"

if [ ! -e "$PORT" ]; then
    echo "Port $PORT not found. Attach the board to WSL in PowerShell, for example:"
    echo "  usbipd.exe attach --wsl --busid 8-4"
    exit 1
fi

pio run -d node-arduino -e t5_headroom -t upload --upload-port "$PORT"
# Already built: this only prints the flash and RAM use again.
pio run -d node-arduino -e t5_headroom | grep -E "^(RAM|Flash):" >"$OUT"

uv run python - "$PORT" "$OUT" <<'EOF'
import sys
import time

import serial

port, out = sys.argv[1], sys.argv[2]
REQUIRED = ("after setup", "connected", "display in use", "after display")


def read_wake(node):
    """Reset the node and return the lines of its wake, up to "sleeping"."""
    # RTS drives the ESP32's EN (reset) pin; DTR (GPIO0) stays high, so the
    # node starts its firmware, not the bootloader.
    node.dtr = False
    node.rts = True
    time.sleep(0.1)
    node.reset_input_buffer()
    node.rts = False
    lines = []
    deadline = time.monotonic() + 60
    while time.monotonic() < deadline:
        line = node.readline().decode(errors="replace").rstrip()
        if not line:
            continue
        print(line)
        lines.append(line)
        if line.startswith("sleeping"):
            break
    return lines


with serial.Serial(port, 115200, timeout=1) as node:
    for attempt in range(1, 4):
        print(f"Resetting the node (attempt {attempt}) and reading its wake...")
        lines = read_wake(node)
        if all(any(line.startswith(p) for line in lines) for p in REQUIRED):
            break
        print("Incomplete wake (no connection or no display), trying again.")
    else:
        sys.exit("No complete wake in 3 attempts.")
with open(out, "a") as f:
    f.write("\n".join(lines) + "\n")
print("Saved to", out)
EOF
