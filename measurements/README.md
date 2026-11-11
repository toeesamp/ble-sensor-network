# Measurements

Energy, timing and resource measurements comparing the C++ firmware
(`node-arduino/`) and the MicroPython firmware (`node-micropython/`) on the
same LilyGO T5 V2.3.1 node, with the same GATT protocol and the same Home
Assistant setup.

## Setup

- Nordic PPK2 in source-meter mode at 3.7 V (LiPo average) on the node's
  battery connector, USB unplugged.
- PPK2 logic inputs D0–D4 to the phase marker pins; logic port VCC to the
  node's 3V3, GND to GND.
- Captured with nRF Connect Power Profiler and exported as CSV to `raw/`.
- Measurement builds: C++ environment `t5_measure_160` (`-D MEASURE_PHASES`,
  160 MHz), MicroPython `MEASURE_PHASES = True` in `phases.py` and
  `_CPU_FREQ = 160_000_000` in `boot.py`. In measurement builds every 5th
  redraw is a full refresh (4 partial refreshes in between, instead of 9), so
  full-refresh wakes come up more often.
- Firmware versions: the git tag `mittaukset-v1`, with the measurement
  settings above. C++: `espressif32@8.0.0`, NimBLE-Arduino 2.5.2.
  MicroPython: v1.29.0 (`ESP32_GENERIC-20260824-v1.29.0.bin`), aioble
  installed with `mpremote mip`.
- MicroPython modules other than `boot.py` and `main.py` are precompiled to
  `.mpy` with `mpy-cross` 1.29.0.post2 (the same version as the firmware).
  Plain `.py` is measured once as a reference.
- Every MicroPython measurement starts right after
  `scripts/flash-micropython.sh` (erase, flash, install aioble, deploy). Each
  write to the node's file system slows down later file lookups, and with
  them the imports on every wake, so files are never copied to the node
  between a fresh flash and a measurement.
- CPU clock: both firmwares were compared at 80, 160 and 240 MHz (80 MHz is
  the lowest clock Bluetooth works at) before protocol v4, and at 160 and
  240 MHz again with protocol v4; the final measurements use 160 MHz for
  both. The defaults differ: 240 MHz in Arduino, 160 MHz in
  MicroPython. C++: environment `t5_measure` (240 MHz), `t5_measure_160` or
  `t5_measure_80`; MicroPython: `_CPU_FREQ` in `boot.py`. The chip's own
  startup, and in MicroPython the interpreter's start before `boot.py`, run
  at the default clock either way.
- The same Raspberry Pi and Home Assistant instance, node position, probe and
  wake interval (60 s plus a random 0–1 s) for both firmwares.

Phase markers (each pin is high while its phase runs):

| Input | GPIO | Phase |
|---|---|---|
| D0 | 25 | setup |
| D1 | 26 | advertising |
| D2 | 27 | connected |
| D3 | 33 | drawing |
| D4 | 21 | refresh (display data sent, refresh, display to sleep) |

## Wake types

Each wake type is averaged separately; a longer period of use is a mix of
these and is calculated from the per-type values. The types of normal use come
from the long sessions; power-up and no-connection wakes do not occur there
(or only by accident) and are captured separately.

| Type | Where it comes from |
|---|---|
| power-up | separate capture: PPK2 power output off for 2–3 s, then on, at least 35 s after the previous wake (the integration polls a node at most every 30 s, so an earlier power-up waits or gets no connection) |
| no refresh | long session: the probe's reading did not change |
| partial refresh | long session: the probe's reading changed |
| full refresh | long session: every 5th redraw in measurement builds |
| no connection, no refresh | separate capture: integration disabled in Home Assistant; the node keeps showing the last outside temperature, so the display does not change |
| no connection, refresh | separate capture: integration disabled and the probe warmed so its reading changes |
| sleep | long session: between wakes |

Wakes are recorded continuously at 10 000 samples/s and picked out by the
analysis script; the app's Scope mode cannot be used, as its window is at most
1 s, shorter than a wake.

## Supply voltage

A few wakes of each firmware are also captured at 4.2 V (full battery) and
3.3 V (nearly empty). They check that the charge per wake hardly depends on
the supply voltage, which is why charge is the main figure, and show whether
either firmware behaves differently near an empty battery.

The sleep current is also recorded against the supply voltage: during one
sleep period the voltage is stepped from 4.2 V down to 3.25 V (0.1 V steps,
10–20 mV steps near 3.3 V, a few seconds each) and the current averaged per
step. Near 3.3 V the board's 3.3 V regulator runs out of headroom, which
changes the sleep current.

## Long sessions

For each firmware, one continuous recording of about 14 hours in normal use
(10 000 samples/s). It gives a realistic mix of wake types, shows anomalies
that short captures would miss, and checks the per-type values: the wake
counts times the per-type charge, plus sleep, should match the measured total.
The Power Profiler cannot export a recording this large in one piece, so it
is exported in parts of at most 8 hours, which the analysis script reads
together.

Reliability is taken from the same sessions: missed and anomalous wakes from
the capture, failed connections from Home Assistant's log (on Home Assistant
OS, `ha core logs`; there is no log file). Home Assistant logs only the first
failed poll in a row, so the number of missed wakes comes from the capture and
the log gives their cause.

## Sleep current

The sleep current is the same for both firmwares, about 620 µA, and is
reported once, averaged over the sleep periods of the long sessions. Almost
all of it flows into the display connection whatever the display controller's
state or the pin levels; the display's supply regulator is always on, so it
cannot be switched off in software. Both firmwares isolate GPIO13 before deep
sleep: its default pull-down would draw another ~80 µA against the SD card
slot's 10 kΩ pull-up.

## Reported values

Per wake type and firmware, mean and standard deviation with the number of
wakes:

- wake-to-advertise time: from the current rising at wake to the advertising
  marker;
- duration and charge of each phase, with boot counted from the wake to the
  setup marker;
- active time and charge per wake (µAh), energy at the supply voltage;
- peak current: at 10 000 samples/s each sample averages 0.1 ms, which lowers
  short spikes, so the true peaks are measured separately from a few wakes at
  100 000 samples/s.

The connected phase depends mostly on Home Assistant, so the firmware's own
phases (boot, setup, advertising start, drawing, refresh) are compared
separately as well as the whole wake. Anomalous wakes (over 15 s, or after a
gap over 1.5 times the usual) are listed and left out of the averages.

## Resource headroom

What is left on the device for a larger program, under the default partition
tables:

- Flash: C++: the app partition's size minus the firmware image. MicroPython:
  the free space in the file system (`os.statvfs`).
- RAM: the lowest free heap during a wake, read after setup, after the
  connection, while the display is in use and after the display. C++: the
  heap's free size, lowest free size since boot and largest free block
  (`heap_caps_*`, `MALLOC_CAP_8BIT`), printed by the `t5_headroom` build;
  `headroom_cpp.sh` flashes it, resets the node and saves the build sizes and
  one full wake's prints to `results/`. MicroPython: the same readings of the
  ESP-IDF heap (`esp32.idf_heap_info`), and separately the MicroPython heap
  (`gc.mem_free()` and `gc.mem_alloc()` after `gc.collect()`); the two heaps
  are reported side by side, not summed. `headroom_micropython.py` runs on the
  node in maintenance mode with
  `mpremote resume run measurements/headroom_micropython.py` and goes through
  one wake itself.

Lines of code are counted with `cloc` (code lines, without blank and comment
lines), leaving out the code used only for measurements (phase markers and
heap prints), the font and the data of the display waveform tables.

## Analysis

```sh
uv run python measurements/analyze_wakes.py [--voltage V] [--commit C] measurements/raw/<capture>.csv ...
```

The script finds each wake from the current, classifies it from the phase
markers and prints the per-wake values and the per-type summary. It reads
any sample rate and files of any size; the parts of one recording are given
together. `--commit` records the measured firmware's commit in the output.
The per-wake values are also saved as CSV in `results/`.
