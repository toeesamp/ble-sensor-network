"""Runs before main.py on every start: sets the CPU clock.

160 MHz is MicroPython's default; the measurements compare both firmwares at
80, 160 and 240 MHz.
"""

import machine

_CPU_FREQ = 160_000_000

machine.freq(_CPU_FREQ)
print("CPU clock:", machine.freq() // 1_000_000, "MHz")
