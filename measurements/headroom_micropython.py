"""Resource headroom of the MicroPython node: free RAM during a wake and free flash.

Runs on the node, not on the PC. Put the node in maintenance mode (hold the
GPIO39 button, press and release RST, release GPIO39 after about a second), so
that main.py has done the wake's setup and returned to the REPL, then run:

    uv run mpremote connect /dev/ttyUSB0 resume run measurements/headroom_micropython.py

"resume" connects without a soft reset, so the setup's objects stay in memory.
The script then runs the rest of a wake by hand (the connection to Home
Assistant and the display) and reads both heaps at each point:

- the MicroPython heap: live data after gc.collect(), and its total size;
- the ESP-IDF heap (data capable): free now, the lowest free since boot (the
  same measure as the C++ firmware's esp_get_minimum_free_heap_size()), and
  the largest free block.

The display is read while it is in use, by wrapping EPD.show and
EPD.show_partial. Flash: the free file system space, where the code lives, and
the partition table. The script's own code takes a few KB of the MicroPython
heap. Press RST afterwards to return the node to normal operation.
"""

import asyncio
import gc
import os
import sys

import esp32

import epd

node = sys.modules.get("node")
if node is None:
    raise SystemExit("node is not loaded: put the node in maintenance mode first")


def print_heap(point):
    gc.collect()
    idf = esp32.idf_heap_info(esp32.HEAP_DATA)
    used = gc.mem_alloc()
    total = gc.mem_free() + used
    free = sum(region[1] for region in idf)
    lowest = sum(region[3] for region in idf)
    largest = max(region[2] for region in idf)
    print(
        f"{point:28} | MicroPython heap in use {used:6} of {total:6} | "
        f"ESP-IDF heap free {free:6}, lowest since boot {lowest:6}, "
        f"largest block {largest:6}"
    )


def read_while_showing(name):
    show = getattr(epd.EPD, name)

    def wrapper(self, *args):
        print_heap(f"display in use ({name})")
        return show(self, *args)

    setattr(epd.EPD, name, wrapper)


print_heap("after setup")
read_while_showing("show")
read_while_showing("show_partial")
probe_centi = node.read_probe(node.probe)
asyncio.run(node.wake_cycle(probe_centi))
print_heap("after connection")
node.show_temperatures(probe_centi)
print_heap("after display")

block_size, _, blocks, free_blocks = os.statvfs("/")[:4]
print(f"file system: {block_size * blocks} B, free {block_size * free_blocks} B")
print("partitions (type, subtype, address, size, label, encrypted):")
for kind in (esp32.Partition.TYPE_APP, esp32.Partition.TYPE_DATA):
    for partition in esp32.Partition.find(kind):
        print("  ", partition.info())
