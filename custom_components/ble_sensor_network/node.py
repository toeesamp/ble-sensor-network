"""GATT client for BLE sensor nodes. Protocol: protocol/README.md."""

from dataclasses import dataclass
import logging
import struct

from bleak.backends.device import BLEDevice
from bleak.exc import BleakCharacteristicNotFoundError
from bleak_retry_connector import BleakClientWithServiceCache, establish_connection

from .const import (
    BATTERY_UUID,
    DONE_UUID,
    INFO_UUID,
    OUTSIDE_TEMPERATURE_UUID,
    PROTOCOL_VERSION,
    TEMPERATURE_PROBE_UUID,
)

_LOGGER = logging.getLogger(__name__)

# Outside temperature value meaning "no value" (0x80)
NO_TEMPERATURE = -128

# Temperature probe value meaning "no value" (0x8000)
NO_TEMPERATURE_PROBE = -32768

# Value written to the done characteristic; the node ignores it.
DONE = b"\x01"


@dataclass
class NodeData:
    """Values read from a node."""

    protocol_version: int
    firmware_variant: int
    battery_mv: int | None
    temperature_probe: float | None


def decode_info(data: bytes) -> tuple[int, int]:
    """Decode the info characteristic into (protocol version, firmware variant)."""
    return struct.unpack("BB", data)


def decode_battery(data: bytes) -> int:
    """Decode the battery voltage characteristic into millivolts."""
    (battery_mv,) = struct.unpack("<H", data)
    return battery_mv


def decode_temperature_probe(data: bytes) -> float | None:
    """Decode the temperature probe characteristic into °C; None means no value."""
    (raw,) = struct.unpack("<h", data)
    if raw == NO_TEMPERATURE_PROBE:
        return None
    return raw / 100


def encode_outside_temperature(celsius: float | None) -> bytes:
    """Encode the outside temperature as whole °C; None means no value."""
    if celsius is None:
        return struct.pack("b", NO_TEMPERATURE)
    return struct.pack("b", max(-127, min(127, round(celsius))))


async def read_node(
    ble_device: BLEDevice, outside_temperature: bytes | None
) -> NodeData:
    """Connect to a node, read its characteristics, write the outside temperature
    and done, and disconnect. If outside_temperature is None, it is not written.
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
            return NodeData(protocol_version, firmware_variant, None, None)
        battery_mv = decode_battery(await client.read_gatt_char(BATTERY_UUID))
        temperature_probe = decode_temperature_probe(
            await client.read_gatt_char(TEMPERATURE_PROBE_UUID)
        )
        if outside_temperature is not None:
            await client.write_gatt_char(
                OUTSIDE_TEMPERATURE_UUID, outside_temperature, response=True
            )
        # Without response: the node ends the connection as soon as it gets this.
        await client.write_gatt_char(DONE_UUID, DONE, response=False)
    except BleakCharacteristicNotFoundError:
        # A stale or partial service cache lacks the characteristic; clearing it
        # makes the next connection discover the node's services again.
        await client.clear_cache()
        raise
    finally:
        # Returns at once if the node has already ended the connection.
        await client.disconnect()
    return NodeData(protocol_version, firmware_variant, battery_mv, temperature_probe)
