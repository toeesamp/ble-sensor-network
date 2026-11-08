"""Tests for decoding node data, using the examples in protocol/README.md."""

import struct
from unittest.mock import AsyncMock, MagicMock, call, patch

from bleak import BleakError
from bleak.exc import BleakCharacteristicNotFoundError
import pytest

from custom_components.ble_sensor_network.const import (
    BATTERY_UUID,
    DONE_UUID,
    INFO_UUID,
    OUTSIDE_TEMPERATURE_UUID,
    TEMPERATURE_PROBE_UUID,
)
from custom_components.ble_sensor_network.node import (
    DONE,
    NodeData,
    decode_battery,
    decode_info,
    decode_temperature_probe,
    encode_outside_temperature,
    read_node,
)

# What a MicroPython node running protocol version 4 returns:
# info 04 02, battery 4260 mV, temperature probe 21.25 °C.
NODE_VALUES = {
    INFO_UUID: b"\x04\x02",
    BATTERY_UUID: b"\xa4\x10",
    TEMPERATURE_PROBE_UUID: b"\x4d\x08",
}


def mock_client(values: dict[str, bytes]) -> MagicMock:
    """Return a fake BLE client that answers reads from the given values."""
    client = MagicMock()
    client.read_gatt_char = AsyncMock(side_effect=lambda uuid: values[uuid])
    client.write_gatt_char = AsyncMock()
    client.disconnect = AsyncMock()
    client.clear_cache = AsyncMock()
    return client


def patch_connection(client: MagicMock):
    """Make read_node connect to the fake client instead of a real node."""
    return patch(
        "custom_components.ble_sensor_network.node.establish_connection",
        AsyncMock(return_value=client),
    )


def test_decode_info() -> None:
    """A MicroPython node running protocol version 4 sends 04 02."""
    assert decode_info(bytes([0x04, 0x02])) == (4, 2)


def test_decode_battery() -> None:
    """4112 mV is sent as 10 10."""
    assert decode_battery(bytes([0x10, 0x10])) == 4112


def test_decode_battery_little_endian() -> None:
    """4260 mV is sent as a4 10, low byte first."""
    assert decode_battery(bytes([0xA4, 0x10])) == 4260


def test_decode_temperature_probe() -> None:
    """21.25 °C is sent as 4d 08."""
    assert decode_temperature_probe(bytes([0x4D, 0x08])) == 21.25


def test_decode_temperature_probe_negative() -> None:
    """−5.5 °C is sent as da fd; the value is signed."""
    assert decode_temperature_probe(bytes([0xDA, 0xFD])) == -5.5


def test_decode_temperature_probe_no_value() -> None:
    """No value is sent as 00 80."""
    assert decode_temperature_probe(bytes([0x00, 0x80])) is None


def test_decode_wrong_length() -> None:
    """Data of the wrong length is rejected."""
    with pytest.raises(struct.error):
        decode_battery(bytes([0x10]))
    with pytest.raises(struct.error):
        decode_info(bytes([0x01, 0x02, 0x03]))
    with pytest.raises(struct.error):
        decode_temperature_probe(bytes([0x4D]))


def test_encode_outside_temperature() -> None:
    """−3 °C is written as fd."""
    assert encode_outside_temperature(-3) == bytes([0xFD])


def test_encode_outside_temperature_no_value() -> None:
    """No value is written as 80."""
    assert encode_outside_temperature(None) == bytes([0x80])


def test_encode_outside_temperature_rounds() -> None:
    """Temperatures are rounded to whole degrees."""
    assert encode_outside_temperature(2.6) == bytes([0x03])
    assert encode_outside_temperature(-2.6) == bytes([0xFD])


def test_encode_outside_temperature_clamps() -> None:
    """Out-of-range temperatures are clamped, never encoded as no value."""
    assert encode_outside_temperature(200) == bytes([0x7F])
    assert encode_outside_temperature(-200) == bytes([0x81])


async def test_read_node() -> None:
    """The characteristics are read, the temperature and then done are written."""
    client = mock_client(NODE_VALUES)
    with patch_connection(client):
        data = await read_node(MagicMock(), b"\xfd")
    assert data == NodeData(
        protocol_version=4,
        firmware_variant=2,
        battery_mv=4260,
        temperature_probe=21.25,
    )
    assert client.write_gatt_char.await_args_list == [
        call(OUTSIDE_TEMPERATURE_UUID, b"\xfd", response=True),
        call(DONE_UUID, DONE, response=False),
    ]
    client.disconnect.assert_awaited_once()


async def test_read_node_without_temperature() -> None:
    """Without a weather source only done is written."""
    client = mock_client(NODE_VALUES)
    with patch_connection(client):
        data = await read_node(MagicMock(), None)
    assert data.battery_mv == 4260
    client.write_gatt_char.assert_awaited_once_with(DONE_UUID, DONE, response=False)


async def test_read_node_protocol_mismatch() -> None:
    """With another protocol version nothing else is read and nothing is
    written, not even done.
    """
    client = mock_client({INFO_UUID: b"\x03\x02"})
    with patch_connection(client):
        data = await read_node(MagicMock(), b"\xfd")
    assert data == NodeData(
        protocol_version=3,
        firmware_variant=2,
        battery_mv=None,
        temperature_probe=None,
    )
    client.read_gatt_char.assert_awaited_once_with(INFO_UUID)
    client.write_gatt_char.assert_not_awaited()
    client.disconnect.assert_awaited_once()


async def test_read_node_disconnects_on_error() -> None:
    """The connection is closed even when a read fails, and done is not written."""
    client = mock_client({})
    client.read_gatt_char.side_effect = BleakError("read failed")
    with patch_connection(client), pytest.raises(BleakError):
        await read_node(MagicMock(), None)
    client.write_gatt_char.assert_not_awaited()
    client.disconnect.assert_awaited_once()
    client.clear_cache.assert_not_awaited()


async def test_read_node_clears_cache_on_missing_characteristic() -> None:
    """A characteristic missing from the cached services clears the cache."""
    client = mock_client({})

    def read(uuid: str) -> bytes:
        if uuid == TEMPERATURE_PROBE_UUID:
            raise BleakCharacteristicNotFoundError(uuid)
        return NODE_VALUES[uuid]

    client.read_gatt_char.side_effect = read
    with patch_connection(client), pytest.raises(BleakCharacteristicNotFoundError):
        await read_node(MagicMock(), None)
    client.clear_cache.assert_awaited_once()
    client.disconnect.assert_awaited_once()
