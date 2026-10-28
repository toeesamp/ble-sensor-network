"""Tests for decoding node data, using the examples in protocol/README.md."""

import struct
from unittest.mock import AsyncMock, MagicMock, patch

from bleak import BleakError
import pytest

from custom_components.ble_sensor_network.const import BATTERY_UUID, INFO_UUID
from custom_components.ble_sensor_network.node import (
    NodeData,
    decode_battery,
    decode_info,
    read_node,
)


def mock_client(values: dict[str, bytes]) -> MagicMock:
    """Return a fake BLE client that answers reads from the given values."""
    client = MagicMock()
    client.read_gatt_char = AsyncMock(side_effect=lambda uuid: values[uuid])
    client.disconnect = AsyncMock()
    return client


def patch_connection(client: MagicMock):
    """Make read_node connect to the fake client instead of a real node."""
    return patch(
        "custom_components.ble_sensor_network.node.establish_connection",
        AsyncMock(return_value=client),
    )


def test_decode_info() -> None:
    """A MicroPython node running protocol version 1 sends 01 02."""
    assert decode_info(bytes([0x01, 0x02])) == (1, 2)


def test_decode_battery() -> None:
    """4112 mV is sent as 10 10."""
    assert decode_battery(bytes([0x10, 0x10])) == 4112


def test_decode_battery_little_endian() -> None:
    """4260 mV is sent as a4 10, low byte first."""
    assert decode_battery(bytes([0xA4, 0x10])) == 4260


def test_decode_wrong_length() -> None:
    """Data of the wrong length is rejected."""
    with pytest.raises(struct.error):
        decode_battery(bytes([0x10]))
    with pytest.raises(struct.error):
        decode_info(bytes([0x01, 0x02, 0x03]))


async def test_read_node() -> None:
    """Info and battery are read, then the connection is closed."""
    client = mock_client({INFO_UUID: b"\x01\x02", BATTERY_UUID: b"\xa4\x10"})
    with patch_connection(client):
        data = await read_node(MagicMock())
    assert data == NodeData(protocol_version=1, firmware_variant=2, battery_mv=4260)
    client.disconnect.assert_awaited_once()


async def test_read_node_protocol_mismatch() -> None:
    """With another protocol version the battery is not read."""
    client = mock_client({INFO_UUID: b"\x02\x02"})
    with patch_connection(client):
        data = await read_node(MagicMock())
    assert data == NodeData(protocol_version=2, firmware_variant=2, battery_mv=None)
    client.read_gatt_char.assert_awaited_once_with(INFO_UUID)
    client.disconnect.assert_awaited_once()


async def test_read_node_disconnects_on_error() -> None:
    """The connection is closed even when a read fails."""
    client = mock_client({})
    client.read_gatt_char.side_effect = BleakError("read failed")
    with patch_connection(client), pytest.raises(BleakError):
        await read_node(MagicMock())
    client.disconnect.assert_awaited_once()
