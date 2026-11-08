"""Constants for the BLE Sensor Network integration."""

# Modified from Home Assistant core's medcom_ble integration (Apache License 2.0).

from datetime import timedelta

DOMAIN = "ble_sensor_network"

# Protocol values, see protocol/README.md
SERVICE_UUID = "ff920001-0445-4d1d-9252-a464832d847b"
INFO_UUID = "ff920002-0445-4d1d-9252-a464832d847b"
BATTERY_UUID = "ff920003-0445-4d1d-9252-a464832d847b"
OUTSIDE_TEMPERATURE_UUID = "ff920004-0445-4d1d-9252-a464832d847b"
TEMPERATURE_PROBE_UUID = "ff920005-0445-4d1d-9252-a464832d847b"
DONE_UUID = "ff920006-0445-4d1d-9252-a464832d847b"

PROTOCOL_VERSION = 4

FIRMWARE_VARIANTS = {1: "Arduino C++", 2: "MicroPython"}

# Options key for the weather entity whose temperature is sent to the node
CONF_WEATHER_ENTITY = "weather_entity"

# Seconds between node wakes (development value, see the wake cycle in the protocol)
WAKE_INTERVAL = 60

# A node is polled at most once per wake: a new poll needs this many seconds
# since the previous one started.
POLL_MIN_INTERVAL = WAKE_INTERVAL / 2

# Seconds a poll may take. A node stays connected for at most 10 s (see the wake
# cycle), so a poll that runs longer would only catch the node's next wake.
POLL_TIMEOUT = 10

# A node is unavailable when it has missed about two wakes.
AVAILABILITY_TIMEOUT = 2 * WAKE_INTERVAL + 60
AVAILABILITY_CHECK_INTERVAL = timedelta(seconds=30)
