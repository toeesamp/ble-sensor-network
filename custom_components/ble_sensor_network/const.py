"""Constants for the BLE Sensor Network integration."""

# Modified from Home Assistant core's medcom_ble integration (Apache License 2.0).

DOMAIN = "ble_sensor_network"

SERVICE_UUID = "ff920001-0445-4d1d-9252-a464832d847b"

# 5 minutes scan interval, which is perfectly
# adequate for background monitoring
DEFAULT_SCAN_INTERVAL = 300

# Units for the radiation monitors
UNIT_CPM = "CPM"
