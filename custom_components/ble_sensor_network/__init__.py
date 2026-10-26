"""The BLE Sensor Network integration."""

# Modified from Home Assistant core's medcom_ble integration (Apache License 2.0).

from homeassistant.components import bluetooth
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryNotReady

from .coordinator import BleSensorNetworkConfigEntry, BleSensorNetworkCoordinator

# Supported platforms
PLATFORMS: list[Platform] = [Platform.SENSOR]


async def async_setup_entry(
    hass: HomeAssistant, entry: BleSensorNetworkConfigEntry
) -> None:
    """Set up a BLE sensor node from a config entry."""

    address = entry.unique_id
    assert address is not None

    ble_device = bluetooth.async_ble_device_from_address(hass, address)
    if not ble_device:
        raise ConfigEntryNotReady(
            f"Could not find BLE sensor node with address {address}"
        )

    coordinator = BleSensorNetworkCoordinator(hass, entry, address)

    await coordinator.async_config_entry_first_refresh()

    entry.runtime_data = coordinator

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)


async def async_unload_entry(
    hass: HomeAssistant, entry: BleSensorNetworkConfigEntry
) -> None:
    """Unload a config entry."""
    await hass.config_entries.async_unload_platforms_or_raise(entry, PLATFORMS)
