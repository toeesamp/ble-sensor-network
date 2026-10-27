"""BLE sensor node firmware (MicroPython). Protocol: protocol/README.md."""

import asyncio
import struct

import aioble
import bluetooth
from machine import ADC, Pin

_SERVICE_UUID = bluetooth.UUID("ff920001-0445-4d1d-9252-a464832d847b")
_INFO_UUID = bluetooth.UUID("ff920002-0445-4d1d-9252-a464832d847b")
_BATTERY_UUID = bluetooth.UUID("ff920003-0445-4d1d-9252-a464832d847b")

_PROTOCOL_VERSION = 1
_FIRMWARE_VARIANT = 2  # MicroPython
_NAME = "BLE Node"

# The battery is measured on GPIO35 through a voltage divider that halves it.
_BATTERY_PIN = 35
_BATTERY_DIVIDER = 2

_ADV_INTERVAL_US = 100_000
_BATTERY_UPDATE_S = 5

ble = bluetooth.BLE()
ble.active(True)
ble.config(addr_mode=0)  # public address

service = aioble.Service(_SERVICE_UUID)
info_char = aioble.Characteristic(service, _INFO_UUID, read=True)
battery_char = aioble.Characteristic(service, _BATTERY_UUID, read=True)
aioble.register_services(service)

adc = ADC(Pin(_BATTERY_PIN), atten=ADC.ATTN_11DB)


def read_battery_mv():
    return adc.read_uv() * _BATTERY_DIVIDER // 1000


async def update_battery():
    while True:
        battery_char.write(struct.pack("<H", read_battery_mv()))
        await asyncio.sleep(_BATTERY_UPDATE_S)


async def advertise():
    while True:
        # Flags and the 128-bit service UUID leave no room for the name in the
        # advertisement, so aioble puts the name in the scan response.
        connection = await aioble.advertise(
            _ADV_INTERVAL_US, name=_NAME, services=[_SERVICE_UUID]
        )
        await connection.disconnected(timeout_ms=None)


async def main():
    info_char.write(struct.pack("BB", _PROTOCOL_VERSION, _FIRMWARE_VARIANT))
    print("address", ble.config("mac"))
    await asyncio.gather(update_battery(), advertise())


asyncio.run(main())
