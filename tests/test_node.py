"""Tests for decoding node data, using the examples in protocol/README.md."""

import struct

import pytest

from custom_components.ble_sensor_network.node import decode_battery, decode_info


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
