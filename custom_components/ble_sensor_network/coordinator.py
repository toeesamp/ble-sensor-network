"""Data update coordinator for the BLE Sensor Network integration."""

# Modified from Home Assistant core's medcom_ble integration (Apache License 2.0).

from datetime import timedelta
import logging
import struct
from typing import override

from bleak import BleakError

from homeassistant.components import bluetooth
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .const import DEFAULT_SCAN_INTERVAL, DOMAIN
from .node import NodeData, read_node

_LOGGER = logging.getLogger(__name__)

type BleSensorNetworkConfigEntry = ConfigEntry[BleSensorNetworkCoordinator]


class BleSensorNetworkCoordinator(DataUpdateCoordinator[NodeData]):
    """Coordinator for BLE sensor node data."""

    config_entry: BleSensorNetworkConfigEntry

    def __init__(
        self, hass: HomeAssistant, entry: BleSensorNetworkConfigEntry, address: str
    ) -> None:
        """Initialize the coordinator."""
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=timedelta(seconds=DEFAULT_SCAN_INTERVAL),
        )
        self._address = address

    @override
    async def _async_update_data(self) -> NodeData:
        """Get data from the BLE sensor node."""
        ble_device = bluetooth.async_ble_device_from_address(self.hass, self._address)
        if ble_device is None:
            raise UpdateFailed(f"Node {self._address} not found")

        try:
            return await read_node(ble_device)
        except (BleakError, TimeoutError) as err:
            raise UpdateFailed(f"Unable to fetch data: {err}") from err
        except struct.error as err:
            raise UpdateFailed(f"Unexpected data from node: {err}") from err
