"""Phase markers for the energy measurements.

Each pin is high while its phase runs, and the PPK2's digital inputs record the
pins with the current. Only active with MEASURE_PHASES set to True; otherwise
the calls do nothing. Importing this module starts the setup phase, so main.py
imports it first.
"""

from machine import Pin

MEASURE_PHASES = False

SETUP = 0
ADVERTISING = 1
CONNECTED = 2
DRAWING = 3
REFRESH = 4

# One pin per phase, in the order above, to the PPK2's D0-D4.
_PHASE_PINS = (25, 26, 27, 33, 21)

_pins = ()


def mark(phase, running):
    if MEASURE_PHASES:
        _pins[phase].value(running)


if MEASURE_PHASES:
    _pins = tuple(Pin(pin, Pin.OUT, value=0) for pin in _PHASE_PINS)
    mark(SETUP, True)
