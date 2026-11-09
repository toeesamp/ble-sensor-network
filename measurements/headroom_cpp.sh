#!/bin/sh
# Resource headroom of the C++ node: free flash and RAM during a wake.
#
# Flashes the t5_headroom build, which prints the heap at the same points of
# the wake as measurements/headroom_micropython.py, and saves the build's flash
# and RAM use and the prints of the first wake with a display refresh to
# measurements/results/headroom-cpp-<date>.txt. The first wake after flashing
# always refreshes the display.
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

echo "Reading the node's output until the first wake with a display refresh..."
uv run python - "$PORT" "$OUT" <<'EOF'
import sys
import time

import serial

port, out = sys.argv[1], sys.argv[2]
lines = []
display_seen = False
with serial.Serial(port, 115200, timeout=1) as node:
    deadline = time.monotonic() + 300
    while time.monotonic() < deadline:
        line = node.readline().decode(errors="replace").rstrip()
        if not line:
            continue
        print(line)
        lines.append(line)
        if line.startswith("display in use"):
            display_seen = True
        if line.startswith("sleeping") and display_seen:
            break
    else:
        sys.exit("No wake with a display refresh within 5 minutes.")
with open(out, "a") as f:
    f.write("\n".join(lines) + "\n")
print("Saved to", out)
EOF
