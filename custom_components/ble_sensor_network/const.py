"""Constants for the BLE Sensor Network integration."""

# Modified from Home Assistant core's medcom_ble integration (Apache License 2.0).

from datetime import timedelta

DOMAIN = "ble_sensor_network"

# Protocol values, see protocol/README.md
SERVICE_UUID = "ff920001-0445-4d1d-9252-a464832d847b"
INFO_UUID = "ff920002-0445-4d1d-9252-a464832d847b"
BATTERY_UUID = "ff920003-0445-4d1d-9252-a464832d847b"

PROTOCOL_VERSION = 1

FIRMWARE_VARIANTS = {1: "Arduino C++", 2: "MicroPython"}

# Seconds between node wakes (development value, see the wake cycle in the protocol)
WAKE_INTERVAL = 60

# A node is unavailable when it has missed about two wakes.
AVAILABILITY_TIMEOUT = 2 * WAKE_INTERVAL + 60
AVAILABILITY_CHECK_INTERVAL = timedelta(seconds=30)
