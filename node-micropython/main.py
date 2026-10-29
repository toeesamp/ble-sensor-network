"""BLE sensor node firmware (MicroPython). Protocol: protocol/README.md."""

import asyncio
import struct

import aioble
import bluetooth
import machine
from machine import ADC, Pin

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

_ADV_INTERVAL_US = 100_000
_ADV_TIMEOUT_MS = 10_000
_CONNECTION_TIMEOUT_MS = 10_000
_SLEEP_MS = 60_000

ble = bluetooth.BLE()
ble.active(True)
ble.config(addr_mode=0)  # public address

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


def print_outside_temperature():
    data = outside_temperature_char.read()
    if len(data) != 1:
        print("no outside temperature")
        return
    (celsius,) = struct.unpack("b", data)
    if celsius == _NO_TEMPERATURE:
        print("outside temperature: no value")
    else:
        print("outside temperature:", celsius)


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
    print_outside_temperature()
    print("sleeping\n")
    machine.deepsleep(_SLEEP_MS)


main()
