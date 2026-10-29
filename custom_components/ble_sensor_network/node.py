"""GATT client for BLE sensor nodes. Protocol: protocol/README.md."""

from dataclasses import dataclass
import logging
import struct

from bleak.backends.device import BLEDevice
from bleak_retry_connector import BleakClientWithServiceCache, establish_connection

from .const import (
    BATTERY_UUID,
    INFO_UUID,
    OUTSIDE_TEMPERATURE_UUID,
    PROTOCOL_VERSION,
)

_LOGGER = logging.getLogger(__name__)

# Outside temperature value meaning "no value" (0x80)
NO_TEMPERATURE = -128


@dataclass
class NodeData:
    """Values read from a node."""

    protocol_version: int
    firmware_variant: int
    battery_mv: int | None


def decode_info(data: bytes) -> tuple[int, int]:
    """Decode the info characteristic into (protocol version, firmware variant)."""
    return struct.unpack("BB", data)


def decode_battery(data: bytes) -> int:
    """Decode the battery voltage characteristic into millivolts."""
    (battery_mv,) = struct.unpack("<H", data)
    return battery_mv


def encode_outside_temperature(celsius: float | None) -> bytes:
    """Encode the outside temperature as whole °C; None means no value."""
    if celsius is None:
        return struct.pack("b", NO_TEMPERATURE)
    return struct.pack("b", max(-127, min(127, round(celsius))))


async def read_node(
    ble_device: BLEDevice, outside_temperature: bytes | None
) -> NodeData:
    """Connect to a node, read its characteristics, write the outside temperature
    and disconnect. If outside_temperature is None, nothing is written.
    """
    client = await establish_connection(
        BleakClientWithServiceCache, ble_device, ble_device.name or ble_device.address
    )
    try:
        protocol_version, firmware_variant = decode_info(
            await client.read_gatt_char(INFO_UUID)
        )
        if protocol_version != PROTOCOL_VERSION:
            _LOGGER.warning(
                "Node %s uses protocol version %s, expected %s; update the firmware",
                ble_device.address,
                protocol_version,
                PROTOCOL_VERSION,
            )
            return NodeData(protocol_version, firmware_variant, None)
        battery_mv = decode_battery(await client.read_gatt_char(BATTERY_UUID))
        if outside_temperature is not None:
            await client.write_gatt_char(
                OUTSIDE_TEMPERATURE_UUID, outside_temperature, response=True
            )
    finally:
        await client.disconnect()
    return NodeData(protocol_version, firmware_variant, battery_mv)
