"""Data update coordinator for the BLE Sensor Network integration."""

# Modified from Home Assistant core's medcom_ble integration (Apache License 2.0).

import asyncio
from datetime import datetime
import logging
import time
from typing import override

from bleak.exc import BleakError

from homeassistant.components.bluetooth import (
    BluetoothChange,
    BluetoothScanningMode,
    BluetoothServiceInfoBleak,
    async_register_advertisement_callback,
)
from homeassistant.components.bluetooth.active_update_coordinator import (
    ActiveBluetoothDataUpdateCoordinator,
)
from homeassistant.components.weather import (
    ATTR_WEATHER_TEMPERATURE,
    ATTR_WEATHER_TEMPERATURE_UNIT,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import UnitOfTemperature
from homeassistant.core import HomeAssistant, State, callback
from homeassistant.helpers import device_registry as dr
from homeassistant.util.unit_conversion import TemperatureConverter

from .const import (
    AVAILABILITY_TIMEOUT,
    CONF_WEATHER_ENTITY,
    FIRMWARE_VARIANTS,
    POLL_MIN_INTERVAL,
    POLL_TIMEOUT,
)
from .node import NodeData, encode_outside_temperature, read_node

_LOGGER = logging.getLogger(__name__)

type BleSensorNetworkConfigEntry = ConfigEntry[BleSensorNetworkCoordinator]


def is_available(last_read_time: float, now: float) -> bool:
    """Return True if the last read is recent enough for the node to count as awake."""
    return now - last_read_time < AVAILABILITY_TIMEOUT


def poll_due(last_poll_start: float | None, now: float) -> bool:
    """Return True if no poll has started during the node's current wake."""
    return last_poll_start is None or now - last_poll_start >= POLL_MIN_INTERVAL


def outside_temperature_celsius(state: State | None) -> float | None:
    """Return a weather entity's current temperature in °C, or None if it has none."""
    if (
        state is None
        or (temperature := state.attributes.get(ATTR_WEATHER_TEMPERATURE)) is None
    ):
        return None
    return TemperatureConverter.convert(
        temperature,
        state.attributes[ATTR_WEATHER_TEMPERATURE_UNIT],
        UnitOfTemperature.CELSIUS,
    )


class BleSensorNetworkCoordinator(ActiveBluetoothDataUpdateCoordinator[NodeData]):
    """Coordinator that reads a node each time it wakes and advertises."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        """Initialize the coordinator."""
        address = entry.unique_id
        assert address is not None
        self._entry = entry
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
        self._last_poll_start: float | None = None

    @callback
    @override
    def _async_start(self) -> None:
        """Start listening, including to advertisements that repeat the previous one."""
        super()._async_start()
        # The node sends the same advertisement on every wake. Home Assistant's
        # normal callback skips unchanged advertisements, this one does not.
        self._on_stop.append(
            async_register_advertisement_callback(
                self.hass, self._async_handle_advertisement, self.address
            )
        )

    @callback
    def _async_handle_advertisement(
        self, service_info: BluetoothServiceInfoBleak
    ) -> None:
        """Handle every advertisement like a changed one."""
        self._async_handle_bluetooth_event(service_info, BluetoothChange.ADVERTISEMENT)

    @property
    def node_available(self) -> bool:
        """Return True if the node has been read recently."""
        return is_available(self._last_read_time, time.monotonic())

    def _needs_poll(
        self,
        service_info: BluetoothServiceInfoBleak,
        seconds_since_last_poll: float | None,
    ) -> bool:
        """Read the node once per wake.

        The node keeps advertising until the connection is up. Without this
        check those advertisements would start another poll after the node
        has gone back to sleep.
        """
        now = time.monotonic()
        if not poll_due(self._last_poll_start, now):
            return False
        self._last_poll_start = now
        return True

    async def _poll(self, service_info: BluetoothServiceInfoBleak) -> NodeData:
        """Connect to the node, read it and send it the outside temperature."""
        # Read on every wake, so a changed option applies without a reload.
        entity_id = self._entry.options.get(CONF_WEATHER_ENTITY)
        outside_temperature = None
        if entity_id is not None:
            outside_temperature = encode_outside_temperature(
                outside_temperature_celsius(self.hass.states.get(entity_id))
            )
        # A poll that outlived the wake would only catch the node's next wake.
        try:
            async with asyncio.timeout(POLL_TIMEOUT):
                return await read_node(service_info.device, outside_temperature)
        except TimeoutError as err:
            raise BleakError(
                f"No connection to the node within {POLL_TIMEOUT} s"
            ) from err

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
        device = device_registry.async_get_device_by_connection(
            (dr.CONNECTION_BLUETOOTH, self.address), self._entry.entry_id
        )
        if device is None:
            return
        variant = FIRMWARE_VARIANTS.get(
            self.data.firmware_variant, f"unknown variant {self.data.firmware_variant}"
        )
        device_registry.async_update_device(
            device.id,
            sw_version=f"{variant}, protocol version {self.data.protocol_version}",
        )

    @callback
    def async_check_availability(self, now: datetime) -> None:
        """Let entities recheck their availability."""
        self.async_update_listeners()
