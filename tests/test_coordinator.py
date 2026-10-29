"""Tests for the node availability rule and the outside temperature source."""

from custom_components.ble_sensor_network.const import AVAILABILITY_TIMEOUT
from custom_components.ble_sensor_network.coordinator import (
    is_available,
    outside_temperature_celsius,
)
from homeassistant.const import UnitOfTemperature
from homeassistant.core import State


def test_available_after_recent_read() -> None:
    """A node read a moment ago is available."""
    assert is_available(last_read_time=1000, now=1010)


def test_unavailable_after_missed_wakes() -> None:
    """A node not read within the timeout is unavailable."""
    assert not is_available(last_read_time=1000, now=1000 + AVAILABILITY_TIMEOUT)


def test_outside_temperature_celsius() -> None:
    """The weather entity's temperature is used as is when it is in °C."""
    state = State(
        "weather.home",
        "cloudy",
        {"temperature": -3, "temperature_unit": UnitOfTemperature.CELSIUS},
    )
    assert outside_temperature_celsius(state) == -3


def test_outside_temperature_fahrenheit() -> None:
    """A temperature in °F is converted to °C."""
    state = State(
        "weather.home",
        "cloudy",
        {"temperature": 50, "temperature_unit": UnitOfTemperature.FAHRENHEIT},
    )
    assert outside_temperature_celsius(state) == 10


def test_outside_temperature_missing_entity() -> None:
    """A weather entity that does not exist gives no value."""
    assert outside_temperature_celsius(None) is None


def test_outside_temperature_unavailable() -> None:
    """An unavailable weather entity has no temperature and gives no value."""
    assert outside_temperature_celsius(State("weather.home", "unavailable")) is None
