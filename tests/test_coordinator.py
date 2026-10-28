"""Tests for the node availability rule."""

from custom_components.ble_sensor_network.const import AVAILABILITY_TIMEOUT
from custom_components.ble_sensor_network.coordinator import is_available


def test_available_after_recent_read() -> None:
    """A node read a moment ago is available."""
    assert is_available(last_read_time=1000, now=1010)


def test_unavailable_after_missed_wakes() -> None:
    """A node not read within the timeout is unavailable."""
    assert not is_available(last_read_time=1000, now=1000 + AVAILABILITY_TIMEOUT)
