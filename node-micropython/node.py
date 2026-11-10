"""BLE sensor node firmware (MicroPython). Protocol: protocol/README.md.

main.py imports this module, which then runs one wake cycle. The code is in a
module rather than in main.py so that it can be precompiled to node.mpy.
"""

import asyncio
import random
import struct
import time

import aioble
import bluetooth
import ds18x20
import framebuf
import machine
from machine import ADC, RTC, SPI, Pin
import onewire

import epd
import phases

_SERVICE_UUID = bluetooth.UUID("ff920001-0445-4d1d-9252-a464832d847b")
_INFO_UUID = bluetooth.UUID("ff920002-0445-4d1d-9252-a464832d847b")
_BATTERY_UUID = bluetooth.UUID("ff920003-0445-4d1d-9252-a464832d847b")
_OUTSIDE_TEMPERATURE_UUID = bluetooth.UUID("ff920004-0445-4d1d-9252-a464832d847b")
_TEMPERATURE_PROBE_UUID = bluetooth.UUID("ff920005-0445-4d1d-9252-a464832d847b")
_DONE_UUID = bluetooth.UUID("ff920006-0445-4d1d-9252-a464832d847b")

_PROTOCOL_VERSION = 4
_FIRMWARE_VARIANT = 2  # MicroPython
_NAME = "BLE Node"

_NO_TEMPERATURE = -128  # 0x80
_NO_TEMPERATURE_PROBE = -32768  # 0x8000

# The battery is measured on GPIO35 through a voltage divider that halves it.
_BATTERY_PIN = 35
_BATTERY_DIVIDER = 2

# DS18B20 temperature probe on GPIO32, read at 10-bit resolution (0.25 °C).
_PROBE_PIN = 32
_PROBE_CONFIG_10_BIT = 0x3F
_PROBE_CONVERSION_MS = 188

# Holding this button at boot skips the wake cycle, so the REPL stays usable.
_BUTTON_PIN = 39

# The SD card slot's chip select: a 10 kΩ pull-up on the board, but GPIO13's
# default pull-down would fight it through the whole sleep (~80 µA).
_SD_CS_PIN = 13

# E-paper display pins on the LilyGO T5 V2.3.1
_EPD_SCK = 18
_EPD_MOSI = 23
_EPD_CS = 5
_EPD_DC = 17
_EPD_RST = 16
_EPD_BUSY = 4

# Landscape screen; the display's memory is portrait.
_SCREEN_WIDTH = 250
_SCREEN_HEIGHT = 122

# Each pixel of the 8x8 font is drawn as a block of this size.
_TEXT_SCALE = 4

# The 8x8 font has no degree sign, so it is drawn from these rows.
_DEGREE_GLYPH = b"\x30\x48\x48\x30\x00\x00\x00\x00"

# A full refresh after this many partial ones clears the ghosting. Measurements
# do it more often, so full-refresh wakes come up sooner.
_PARTIAL_REFRESHES_PER_FULL = 4 if phases.MEASURE_PHASES else 9

# Kept in RTC memory: the probe in 0.1 °C, the outside temperature in °C, and
# the partial refreshes since the last full one.
_SHOWN_FORMAT = "<hbB"

_ADV_INTERVAL_US = 100_000
_ADV_TIMEOUT_MS = 10_000
_CONNECTION_TIMEOUT_MS = 10_000
_SLEEP_MS = 60_000
# Up to this much is added to each sleep at random, so that the wakes do not
# line up with Home Assistant's periodic work (such as its Bluetooth stack's
# once-a-second tick) or with other nodes' wakes. With a fixed period, a wake
# would always meet such work at the same point, or drift past it at a rate
# that depends on how long the wake itself takes.
_SLEEP_JITTER_MS = 1_000


def start_probe_conversion():
    """Start a temperature conversion; return (sensor, rom, start time) or None."""
    try:
        sensor = ds18x20.DS18X20(onewire.OneWire(Pin(_PROBE_PIN)))
        roms = sensor.scan()
        if not roms:
            print("temperature probe error: not found")
            return None
        rom = roms[0]
        # Alarm thresholds (unused) and the resolution.
        sensor.write_scratch(rom, bytes([0, 0, _PROBE_CONFIG_10_BIT]))
        sensor.convert_temp()
        return sensor, rom, time.ticks_ms()
    except Exception as e:
        print("temperature probe error:", e)
        return None


def read_probe(probe):
    """Return the probe temperature in 0.01 °C, or the no-value marker."""
    if probe is None:
        return _NO_TEMPERATURE_PROBE
    sensor, rom, started = probe
    remaining = _PROBE_CONVERSION_MS - time.ticks_diff(time.ticks_ms(), started)
    if remaining > 0:
        time.sleep_ms(remaining)
    try:
        scratch = sensor.read_scratch(rom)
    except Exception as e:
        print("temperature probe error:", e)
        return _NO_TEMPERATURE_PROBE
    (raw,) = struct.unpack("<h", scratch[:2])
    # Steps of 1/16 °C; at 10-bit resolution the two lowest bits are undefined.
    return (raw & ~0x3) * 100 // 16


# Started before Bluetooth, so the conversion runs while Bluetooth starts up.
probe = start_probe_conversion()

ble = bluetooth.BLE()
ble.active(True)
ble.config(addr_mode=0)  # public address
ble.config(gap_name=_NAME)  # name a connected client reads; default is "MPY ESP32"

service = aioble.Service(_SERVICE_UUID)
info_char = aioble.Characteristic(service, _INFO_UUID, read=True)
battery_char = aioble.Characteristic(service, _BATTERY_UUID, read=True)
outside_temperature_char = aioble.Characteristic(
    service, _OUTSIDE_TEMPERATURE_UUID, write=True
)
temperature_probe_char = aioble.Characteristic(
    service, _TEMPERATURE_PROBE_UUID, read=True
)
done_char = aioble.Characteristic(service, _DONE_UUID, write_no_response=True)
aioble.register_services(service)

adc = ADC(Pin(_BATTERY_PIN), atten=ADC.ATTN_11DB)


def read_battery_mv():
    return adc.read_uv() * _BATTERY_DIVIDER // 1000


def round_to_tenths(centi):
    """Round 0.01 °C to tenths, halves away from zero."""
    tenths = (abs(centi) + 5) // 10
    return tenths if centi >= 0 else -tenths


def probe_text(tenths):
    if tenths == _NO_TEMPERATURE_PROBE:
        return "--"
    sign = "-" if tenths < 0 else ""
    return "{}{}.{}°C".format(sign, abs(tenths) // 10, abs(tenths) % 10)


def outside_text(celsius):
    return "--" if celsius == _NO_TEMPERATURE else "{}°C".format(celsius)


def draw_large_text(display, text, top):
    """Draw text centred horizontally on the landscape screen."""
    char_size = 8 * _TEXT_SCALE
    left = (_SCREEN_WIDTH - len(text) * char_size) // 2
    glyph_buffer = bytearray(8)
    glyph = framebuf.FrameBuffer(glyph_buffer, 8, 8, framebuf.MONO_HLSB)
    for i, char in enumerate(text):
        if char == "°":
            glyph_buffer[:] = _DEGREE_GLYPH
        else:
            glyph.fill(0)
            glyph.text(char, 0, 0, 1)
        for gy in range(8):
            for gx in range(8):
                if glyph.pixel(gx, gy):
                    x = left + (i * 8 + gx) * _TEXT_SCALE
                    y = top + gy * _TEXT_SCALE
                    # Landscape (x, y) is (y, 249 - x) in the display's memory.
                    display.fill_rect(
                        y,
                        _SCREEN_WIDTH - x - _TEXT_SCALE,
                        _TEXT_SCALE,
                        _TEXT_SCALE,
                        epd.BLACK,
                    )


def draw_temperatures(display, probe_tenths, outside):
    display.fill(epd.WHITE)
    # Two lines with equal space above, between and below them.
    line_height = 8 * _TEXT_SCALE
    space = (_SCREEN_HEIGHT - 2 * line_height) // 3
    draw_large_text(display, probe_text(probe_tenths), space)
    draw_large_text(display, outside_text(outside), 2 * space + line_height)


def show_temperatures(probe_centi):
    # RTC memory survives deep sleep and holds what the display shows.
    rtc = RTC()
    last = rtc.memory()
    if len(last) == struct.calcsize(_SHOWN_FORMAT):
        last_probe, last_outside, partial_count = struct.unpack(_SHOWN_FORMAT, last)
    else:
        # After power-on, or from older firmware: what the display shows is unknown.
        last_probe, last_outside, partial_count = None, _NO_TEMPERATURE, None
    data = bytes(outside_temperature_char.read())
    if len(data) == 1:
        (outside,) = struct.unpack("b", data)
    else:
        print("no outside temperature")
        outside = last_outside
    if probe_centi == _NO_TEMPERATURE_PROBE:
        probe_tenths = _NO_TEMPERATURE_PROBE
    else:
        probe_tenths = round_to_tenths(probe_centi)
    if (probe_tenths, outside) == (last_probe, last_outside):
        print("temperatures unchanged")
        return
    texts = (probe_text(probe_tenths), outside_text(outside))
    spi = SPI(2, baudrate=4_000_000, sck=Pin(_EPD_SCK), mosi=Pin(_EPD_MOSI))
    display = epd.EPD(spi, _EPD_CS, _EPD_DC, _EPD_RST, _EPD_BUSY)
    if partial_count is None or partial_count >= _PARTIAL_REFRESHES_PER_FULL:
        print("drawing", texts[0], "/", texts[1], "(full refresh)")
        phases.mark(phases.DRAWING, True)
        draw_temperatures(display, probe_tenths, outside)
        phases.mark(phases.DRAWING, False)
        phases.mark(phases.REFRESH, True)
        display.show()
        partial_count = 0
    else:
        print("drawing", texts[0], "/", texts[1], "(partial refresh)")
        phases.mark(phases.DRAWING, True)
        # The panel's own memory is not reliable after deep sleep, so the
        # image it shows now is drawn again from the values in RTC memory.
        draw_temperatures(display, last_probe, last_outside)
        old_image = bytes(display.buffer)
        draw_temperatures(display, probe_tenths, outside)
        phases.mark(phases.DRAWING, False)
        phases.mark(phases.REFRESH, True)
        display.show_partial(old_image)
        partial_count += 1
    display.sleep()
    phases.mark(phases.REFRESH, False)
    rtc.memory(struct.pack(_SHOWN_FORMAT, probe_tenths, outside, partial_count))


async def wake_cycle(probe_centi):
    info_char.write(struct.pack("BB", _PROTOCOL_VERSION, _FIRMWARE_VARIANT))
    battery_char.write(struct.pack("<H", read_battery_mv()))
    temperature_probe_char.write(struct.pack("<h", probe_centi))
    # Empty until Home Assistant writes it during this wake.
    outside_temperature_char.write(b"")
    phases.mark(phases.SETUP, False)
    phases.mark(phases.ADVERTISING, True)
    try:
        # Flags and the 128-bit service UUID leave no room for the name in the
        # advertisement, so aioble puts the name in the scan response.
        connection = await aioble.advertise(
            _ADV_INTERVAL_US,
            name=_NAME,
            services=[_SERVICE_UUID],
            timeout_ms=_ADV_TIMEOUT_MS,
        )
        phases.mark(phases.ADVERTISING, False)
        phases.mark(phases.CONNECTED, True)
        print("connected")
        with connection.timeout(_CONNECTION_TIMEOUT_MS):
            await done_char.written()
        # Home Assistant is done: end the connection without waiting for it.
        await connection.disconnect()
    except aioble.DeviceDisconnectedError:
        # Home Assistant disconnected without writing done.
        pass
    except asyncio.TimeoutError:
        print("timeout")
    # For the timeouts; otherwise these phases have already ended.
    phases.mark(phases.ADVERTISING, False)
    phases.mark(phases.CONNECTED, False)


def main():
    if Pin(_BUTTON_PIN, Pin.IN).value() == 0:
        print("button held at boot: maintenance mode, not sleeping")
        return
    probe_centi = read_probe(probe)
    print("temperature probe:", probe_centi / 100)
    asyncio.run(wake_cycle(probe_centi))
    try:
        show_temperatures(probe_centi)
    except Exception as e:
        # A display problem must not keep the node awake.
        phases.mark(phases.DRAWING, False)
        phases.mark(phases.REFRESH, False)
        print("display error:", e)
    print("sleeping\n")
    # No pulls, held through the sleep (see _SD_CS_PIN).
    Pin(_SD_CS_PIN, Pin.IN, pull=None, hold=True)
    machine.deepsleep(_SLEEP_MS + random.randrange(_SLEEP_JITTER_MS))


main()
