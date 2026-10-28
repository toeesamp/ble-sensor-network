"""The BLE Sensor Network integration."""

# Modified from Home Assistant core's medcom_ble integration (Apache License 2.0).

from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers.event import async_track_time_interval

from .const import AVAILABILITY_CHECK_INTERVAL
from .coordinator import BleSensorNetworkConfigEntry, BleSensorNetworkCoordinator

# Supported platforms
PLATFORMS: list[Platform] = [Platform.SENSOR]


async def async_setup_entry(
    hass: HomeAssistant, entry: BleSensorNetworkConfigEntry
) -> bool:
    """Set up a BLE sensor node from a config entry."""

    address = entry.unique_id
    assert address is not None

    # The node is asleep most of the time, so setup does not connect to it.
    # The coordinator reads it the next time it wakes and advertises.
    coordinator = BleSensorNetworkCoordinator(hass, address)
    entry.runtime_data = coordinator

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    entry.async_on_unload(coordinator.async_start())
    entry.async_on_unload(
        async_track_time_interval(
            hass, coordinator.async_check_availability, AVAILABILITY_CHECK_INTERVAL
        )
    )

    return True


async def async_unload_entry(
    hass: HomeAssistant, entry: BleSensorNetworkConfigEntry
) -> bool:
    """Unload a config entry."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
