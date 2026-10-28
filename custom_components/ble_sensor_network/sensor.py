"""Support for BLE sensor node sensors."""

# Modified from Home Assistant core's medcom_ble integration (Apache License 2.0).

from typing import override

from homeassistant.components.bluetooth.passive_update_coordinator import (
    PassiveBluetoothCoordinatorEntity,
)
from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import UnitOfElectricPotential
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import CONNECTION_BLUETOOTH, DeviceInfo
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import BleSensorNetworkConfigEntry, BleSensorNetworkCoordinator

BATTERY_VOLTAGE = SensorEntityDescription(
    key="battery_voltage",
    translation_key="battery_voltage",
    device_class=SensorDeviceClass.VOLTAGE,
    native_unit_of_measurement=UnitOfElectricPotential.MILLIVOLT,
    state_class=SensorStateClass.MEASUREMENT,
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: BleSensorNetworkConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up BLE sensor node sensors."""
    async_add_entities(
        [BleSensorNetworkSensor(entry.runtime_data, entry.title, BATTERY_VOLTAGE)]
    )


class BleSensorNetworkSensor(
    PassiveBluetoothCoordinatorEntity[BleSensorNetworkCoordinator], SensorEntity
):
    """Sensor entity of a BLE sensor node."""

    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: BleSensorNetworkCoordinator,
        device_name: str,
        entity_description: SensorEntityDescription,
    ) -> None:
        """Populate the entity with relevant data."""
        super().__init__(coordinator)
        self.entity_description = entity_description
        self._attr_unique_id = f"{coordinator.address}_{entity_description.key}"
        self._attr_device_info = DeviceInfo(
            connections={(CONNECTION_BLUETOOTH, coordinator.address)},
            name=device_name,
        )

    @property
    @override
    def available(self) -> bool:
        """Return True if the node has been read recently."""
        return self.coordinator.node_available

    @property
    @override
    def native_value(self) -> int | None:
        """Return the value reported by the sensor."""
        if self.coordinator.data is None:
            return None
        return self.coordinator.data.battery_mv
