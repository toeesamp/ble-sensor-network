#!/bin/sh
# Install the editor files for node-micropython/: type stubs for MicroPython's
# own modules and the aioble source, into node-micropython/typings/ (git-ignored).
# They let the editor check imports and complete code; they are never copied to
# the node, and the firmware does not need them. Run after cloning, and again
# when the node's MicroPython or aioble version changes.
set -e
cd "$(dirname "$0")/.."

TYPINGS=node-micropython/typings

# Remove files left over from older versions.
rm -rf "$TYPINGS"

# Stubs for MicroPython 1.29.0 on the ESP32; the version is pinned in the
# micropython-stubs group in pyproject.toml.
uv pip install --group micropython-stubs --target "$TYPINGS"

# aioble has no stub package, so its source is used instead. The node has the
# version that `mpremote mip install aioble` installs. File hashes (the start
# of each file's SHA-256) are from
# https://micropython.org/pi/v2/package/py/aioble/latest.json; update the
# version and the hashes together.
AIOBLE_VERSION=0.6.2
AIOBLE_FILES="
__init__.py b142cf55
core.py 71369f2d
device.py 55c3201c
peripheral.py 2db4092a
server.py 303184d4
central.py d4edf9e3
client.py 4361e4bf
l2cap.py 784dc6cb
security.py 9121b618
"

mkdir -p "$TYPINGS/aioble"
echo "$AIOBLE_FILES" | while read -r name hash; do
    [ -n "$name" ] || continue
    prefix=$(echo "$hash" | cut -c1-2)
    curl -sSf "https://micropython.org/pi/v2/file/$prefix/$hash" -o "$TYPINGS/aioble/$name"
    actual=$(sha256sum "$TYPINGS/aioble/$name" | cut -c1-8)
    if [ "$actual" != "$hash" ]; then
        echo "aioble/$name: hash $actual, expected $hash" >&2
        exit 1
    fi
done
echo "Installed aioble $AIOBLE_VERSION."
