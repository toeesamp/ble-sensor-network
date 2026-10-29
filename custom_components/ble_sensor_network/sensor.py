"""Support for BLE sensor node sensors."""

# Modified from Home Assistant core's medcom_ble integration (Apache License 2.0).

from collections.abc import Callable
from dataclasses import dataclass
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
from homeassistant.const import UnitOfElectricPotential, UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import CONNECTION_BLUETOOTH, DeviceInfo
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import BleSensorNetworkConfigEntry, BleSensorNetworkCoordinator
from .node import NodeData


@dataclass(frozen=True, kw_only=True)
class BleSensorNetworkSensorDescription(SensorEntityDescription):
    """Describes a sensor of a BLE sensor node."""

    value_fn: Callable[[NodeData], float | None]


SENSORS = (
    BleSensorNetworkSensorDescription(
        key="battery_voltage",
        translation_key="battery_voltage",
        device_class=SensorDeviceClass.VOLTAGE,
        native_unit_of_measurement=UnitOfElectricPotential.MILLIVOLT,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda data: data.battery_mv,
    ),
    BleSensorNetworkSensorDescription(
        key="temperature_probe",
        translation_key="temperature_probe",
        device_class=SensorDeviceClass.TEMPERATURE,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=2,
        value_fn=lambda data: data.temperature_probe,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: BleSensorNetworkConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up BLE sensor node sensors."""
    async_add_entities(
        BleSensorNetworkSensor(entry.runtime_data, entry.title, description)
        for description in SENSORS
    )


class BleSensorNetworkSensor(
    PassiveBluetoothCoordinatorEntity[BleSensorNetworkCoordinator], SensorEntity
):
    """Sensor entity of a BLE sensor node."""

    _attr_has_entity_name = True
    entity_description: BleSensorNetworkSensorDescription

    def __init__(
        self,
        coordinator: BleSensorNetworkCoordinator,
        device_name: str,
        entity_description: BleSensorNetworkSensorDescription,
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
    def native_value(self) -> float | None:
        """Return the value reported by the sensor."""
        if self.coordinator.data is None:
            return None
        return self.entity_description.value_fn(self.coordinator.data)
