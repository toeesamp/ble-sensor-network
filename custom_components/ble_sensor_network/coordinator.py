"""Data update coordinator for the BLE Sensor Network integration."""

# Modified from Home Assistant core's medcom_ble integration (Apache License 2.0).

from datetime import datetime
import logging
import time
from typing import override

from homeassistant.components.bluetooth import (
    BluetoothScanningMode,
    BluetoothServiceInfoBleak,
)
from homeassistant.components.bluetooth.active_update_coordinator import (
    ActiveBluetoothDataUpdateCoordinator,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import device_registry as dr

from .const import AVAILABILITY_TIMEOUT, FIRMWARE_VARIANTS
from .node import NodeData, read_node

_LOGGER = logging.getLogger(__name__)

type BleSensorNetworkConfigEntry = ConfigEntry[BleSensorNetworkCoordinator]


def is_available(last_read_time: float, now: float) -> bool:
    """Return True if the last read is recent enough for the node to count as awake."""
    return now - last_read_time < AVAILABILITY_TIMEOUT


class BleSensorNetworkCoordinator(ActiveBluetoothDataUpdateCoordinator[NodeData]):
    """Coordinator that reads a node each time it wakes and advertises."""

    def __init__(self, hass: HomeAssistant, address: str) -> None:
        """Initialize the coordinator."""
        super().__init__(
            hass,
            _LOGGER,
            address=address,
            mode=BluetoothScanningMode.ACTIVE,
            needs_poll_method=self._needs_poll,
            poll_method=self._poll,
            connectable=True,
        )
        # Counted from setup, so a new or restarted entry is not unavailable at once.
        self._last_read_time = time.monotonic()

    @property
    def node_available(self) -> bool:
        """Return True if the node has been read recently."""
        return is_available(self._last_read_time, time.monotonic())

    def _needs_poll(
        self,
        service_info: BluetoothServiceInfoBleak,
        seconds_since_last_poll: float | None,
    ) -> bool:
        """Read the node on every advertisement; the node only advertises when awake."""
        return True

    async def _poll(self, service_info: BluetoothServiceInfoBleak) -> NodeData:
        """Connect to the node and read it."""
        return await read_node(service_info.device)

    @callback
    @override
    def _async_handle_bluetooth_poll(self) -> None:
        """Handle a successful read."""
        self._last_read_time = time.monotonic()
        self._async_update_device_info()
        super()._async_handle_bluetooth_poll()

    @callback
    def _async_update_device_info(self) -> None:
        """Show the node's firmware variant and protocol version on the device."""
        device_registry = dr.async_get(self.hass)
        device = device_registry.async_get_device(
            connections={(dr.CONNECTION_BLUETOOTH, self.address)}
        )
        if device is None:
            return
        variant = FIRMWARE_VARIANTS.get(
            self.data.firmware_variant, f"unknown variant {self.data.firmware_variant}"
        )
        device_registry.async_update_device(
            device.id, sw_version=f"{variant}, protocol {self.data.protocol_version}"
        )

    @callback
    def async_check_availability(self, now: datetime) -> None:
        """Let entities recheck their availability."""
        self.async_update_listeners()
