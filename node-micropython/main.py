"""BLE sensor node firmware (MicroPython). Protocol: protocol/README.md."""

import asyncio
import struct

import aioble
import bluetooth
import framebuf
import machine
from machine import ADC, RTC, SPI, Pin

import epd

_SERVICE_UUID = bluetooth.UUID("ff920001-0445-4d1d-9252-a464832d847b")
_INFO_UUID = bluetooth.UUID("ff920002-0445-4d1d-9252-a464832d847b")
_BATTERY_UUID = bluetooth.UUID("ff920003-0445-4d1d-9252-a464832d847b")
_OUTSIDE_TEMPERATURE_UUID = bluetooth.UUID("ff920004-0445-4d1d-9252-a464832d847b")

_PROTOCOL_VERSION = 2
_FIRMWARE_VARIANT = 2  # MicroPython
_NAME = "BLE Node"

_NO_TEMPERATURE = -128  # 0x80

# The battery is measured on GPIO35 through a voltage divider that halves it.
_BATTERY_PIN = 35
_BATTERY_DIVIDER = 2

# Holding this button at boot skips the wake cycle, so the REPL stays usable.
_BUTTON_PIN = 39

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
_TEXT_SCALE = 5

# The 8x8 font has no degree sign, so it is drawn from these rows.
_DEGREE_GLYPH = b"\x30\x48\x48\x30\x00\x00\x00\x00"

_ADV_INTERVAL_US = 100_000
_ADV_TIMEOUT_MS = 10_000
_CONNECTION_TIMEOUT_MS = 10_000
_SLEEP_MS = 60_000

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
aioble.register_services(service)

adc = ADC(Pin(_BATTERY_PIN), atten=ADC.ATTN_11DB)


def read_battery_mv():
    return adc.read_uv() * _BATTERY_DIVIDER // 1000


def draw_large_text(display, text):
    """Draw text centred on the landscape screen."""
    char_size = 8 * _TEXT_SCALE
    left = (_SCREEN_WIDTH - len(text) * char_size) // 2
    top = (_SCREEN_HEIGHT - char_size) // 2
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


def show_outside_temperature():
    data = bytes(outside_temperature_char.read())
    if len(data) != 1:
        print("no outside temperature")
        return
    # RTC memory survives deep sleep and holds the value last drawn.
    rtc = RTC()
    if rtc.memory() == data:
        print("outside temperature unchanged")
        return
    (celsius,) = struct.unpack("b", data)
    text = "--" if celsius == _NO_TEMPERATURE else "{}°C".format(celsius)
    print("drawing", text)
    spi = SPI(2, baudrate=4_000_000, sck=Pin(_EPD_SCK), mosi=Pin(_EPD_MOSI))
    display = epd.EPD(spi, _EPD_CS, _EPD_DC, _EPD_RST, _EPD_BUSY)
    display.fill(epd.WHITE)
    draw_large_text(display, text)
    display.show()
    display.sleep()
    rtc.memory(data)


async def wake_cycle():
    info_char.write(struct.pack("BB", _PROTOCOL_VERSION, _FIRMWARE_VARIANT))
    battery_char.write(struct.pack("<H", read_battery_mv()))
    # Empty until Home Assistant writes it during this wake.
    outside_temperature_char.write(b"")
    try:
        # Flags and the 128-bit service UUID leave no room for the name in the
        # advertisement, so aioble puts the name in the scan response.
        connection = await aioble.advertise(
            _ADV_INTERVAL_US,
            name=_NAME,
            services=[_SERVICE_UUID],
            timeout_ms=_ADV_TIMEOUT_MS,
        )
        print("connected")
        await connection.disconnected(timeout_ms=_CONNECTION_TIMEOUT_MS)
    except asyncio.TimeoutError:
        print("timeout")


def main():
    if Pin(_BUTTON_PIN, Pin.IN).value() == 0:
        print("button held at boot: maintenance mode, not sleeping")
        return
    asyncio.run(wake_cycle())
    try:
        show_outside_temperature()
    except Exception as e:
        # A display problem must not keep the node awake.
        print("display error:", e)
    print("sleeping\n")
    machine.deepsleep(_SLEEP_MS)


main()
