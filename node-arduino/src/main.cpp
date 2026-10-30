// BLE sensor node firmware (Arduino C++). Protocol: protocol/README.md.

#include <Arduino.h>
#include <DallasTemperature.h>
#include <NimBLEDevice.h>
#include <OneWire.h>

constexpr char SERVICE_UUID[] = "ff920001-0445-4d1d-9252-a464832d847b";
constexpr char INFO_UUID[] = "ff920002-0445-4d1d-9252-a464832d847b";
constexpr char BATTERY_UUID[] = "ff920003-0445-4d1d-9252-a464832d847b";
constexpr char OUTSIDE_TEMPERATURE_UUID[] = "ff920004-0445-4d1d-9252-a464832d847b";
constexpr char TEMPERATURE_PROBE_UUID[] = "ff920005-0445-4d1d-9252-a464832d847b";

constexpr uint8_t PROTOCOL_VERSION = 3;
constexpr uint8_t FIRMWARE_VARIANT = 1;  // Arduino C++
constexpr char NAME[] = "BLE Node";

constexpr int8_t NO_TEMPERATURE = INT8_MIN;          // 0x80
constexpr int16_t NO_TEMPERATURE_PROBE = INT16_MIN;  // 0x8000

// The battery is measured on GPIO35 through a voltage divider that halves it.
constexpr uint8_t BATTERY_PIN = 35;
constexpr uint32_t BATTERY_DIVIDER = 2;

// DS18B20 temperature probe on GPIO32, read at 10-bit resolution (0.25 °C).
constexpr uint8_t PROBE_PIN = 32;
constexpr uint8_t PROBE_RESOLUTION = 10;

constexpr uint16_t ADV_INTERVAL = 160;  // 100 ms in units of 0.625 ms
constexpr uint32_t ADV_TIMEOUT_MS = 10'000;
constexpr uint32_t CONNECTION_TIMEOUT_MS = 10'000;
constexpr uint64_t SLEEP_US = 60'000'000ULL;

OneWire oneWire(PROBE_PIN);
DallasTemperature probe(&oneWire);
DeviceAddress probeAddress;
bool probeFound = false;
unsigned long probeStarted;

NimBLECharacteristic* infoChar;
NimBLECharacteristic* batteryChar;
NimBLECharacteristic* outsideTemperatureChar;
NimBLECharacteristic* temperatureProbeChar;

// Set by NimBLE's own task, read by the wake cycle.
volatile bool connected = false;
volatile bool disconnected = false;

class ServerCallbacks : public NimBLEServerCallbacks {
  void onConnect(NimBLEServer* server, NimBLEConnInfo& connInfo) override {
    connected = true;
  }

  void onDisconnect(NimBLEServer* server, NimBLEConnInfo& connInfo,
                    int reason) override {
    disconnected = true;
  }
};

// Starts a temperature conversion without waiting for it.
void startProbeConversion() {
  probe.begin();
  if (!probe.getAddress(probeAddress, 0)) {
    Serial.println("temperature probe error: not found");
    return;
  }
  probe.setResolution(probeAddress, PROBE_RESOLUTION);
  probe.setWaitForConversion(false);
  probeStarted = probe.requestTemperatures().timestamp;
  probeFound = true;
}

// Returns the probe temperature in 0.01 °C, or the no-value marker.
int16_t readProbe() {
  if (!probeFound) {
    return NO_TEMPERATURE_PROBE;
  }
  const unsigned long conversionMs =
      DallasTemperature::millisToWaitForConversion(PROBE_RESOLUTION);
  const unsigned long elapsed = millis() - probeStarted;
  if (elapsed < conversionMs) {
    delay(conversionMs - elapsed);
  }
  // In 1/128 °C; the library's error values are all at or below this.
  const int32_t raw = probe.getTemp(probeAddress);
  if (raw <= DEVICE_DISCONNECTED_RAW) {
    Serial.println("temperature probe error: read failed");
    return NO_TEMPERATURE_PROBE;
  }
  // At 10-bit resolution the two lowest bits of the sensor's 1/16 °C value
  // are undefined; here they are shifted left by 3.
  return int16_t((raw & ~0x18) * 100 / 128);
}

void setUpBle() {
  NimBLEDevice::init(NAME);  // also the name a connected client reads
  NimBLEDevice::setOwnAddrType(BLE_OWN_ADDR_PUBLIC);

  NimBLEServer* server = NimBLEDevice::createServer();
  server->setCallbacks(new ServerCallbacks());
  // The node goes to sleep after the disconnect instead.
  server->advertiseOnDisconnect(false);

  NimBLEService* service = server->createService(SERVICE_UUID);
  infoChar = service->createCharacteristic(INFO_UUID, NIMBLE_PROPERTY::READ);
  batteryChar =
      service->createCharacteristic(BATTERY_UUID, NIMBLE_PROPERTY::READ);
  outsideTemperatureChar = service->createCharacteristic(
      OUTSIDE_TEMPERATURE_UUID, NIMBLE_PROPERTY::WRITE);
  temperatureProbeChar = service->createCharacteristic(
      TEMPERATURE_PROBE_UUID, NIMBLE_PROPERTY::READ);

  // Flags and the 128-bit service UUID leave no room for the name in the
  // advertisement, so the name goes in the scan response.
  NimBLEAdvertisementData advertisementData;
  advertisementData.setFlags(BLE_HS_ADV_F_DISC_GEN | BLE_HS_ADV_F_BREDR_UNSUP);
  advertisementData.setCompleteServices(NimBLEUUID(SERVICE_UUID));
  NimBLEAdvertisementData scanResponseData;
  scanResponseData.setName(NAME);

  NimBLEAdvertising* advertising = NimBLEDevice::getAdvertising();
  // Also keeps the scan response if NimBLE has to set the data again.
  advertising->enableScanResponse(true);
  advertising->setAdvertisementData(advertisementData);
  advertising->setScanResponseData(scanResponseData);
  advertising->setMinInterval(ADV_INTERVAL);
  advertising->setMaxInterval(ADV_INTERVAL);
}

uint16_t readBatteryMv() {
  return analogReadMilliVolts(BATTERY_PIN) * BATTERY_DIVIDER;
}

void wakeCycle(int16_t probeCenti) {
  const uint8_t info[] = {PROTOCOL_VERSION, FIRMWARE_VARIANT};
  infoChar->setValue(info, sizeof(info));
  const uint16_t batteryMv = readBatteryMv();
  const uint8_t battery[] = {uint8_t(batteryMv & 0xFF), uint8_t(batteryMv >> 8)};
  batteryChar->setValue(battery, sizeof(battery));
  const uint16_t probeValue = uint16_t(probeCenti);
  const uint8_t probeBytes[] = {uint8_t(probeValue & 0xFF),
                                uint8_t(probeValue >> 8)};
  temperatureProbeChar->setValue(probeBytes, sizeof(probeBytes));
  // Empty until Home Assistant writes it during this wake.
  outsideTemperatureChar->setValue(static_cast<const uint8_t*>(nullptr), 0);

  NimBLEDevice::getAdvertising()->start(ADV_TIMEOUT_MS);
  uint32_t start = millis();
  while (!connected && millis() - start < ADV_TIMEOUT_MS) {
    delay(10);
  }
  if (!connected) {
    Serial.println("timeout");
    return;
  }
  Serial.println("connected");
  start = millis();
  while (!disconnected && millis() - start < CONNECTION_TIMEOUT_MS) {
    delay(10);
  }
  if (!disconnected) {
    Serial.println("timeout");
  }
}

int8_t readOutsideTemperature() {
  const NimBLEAttValue value = outsideTemperatureChar->getValue();
  if (value.size() != 1) {
    Serial.println("no outside temperature");
    return NO_TEMPERATURE;
  }
  return int8_t(value.data()[0]);
}

void setup() {
  Serial.begin(115200);
  // Started before Bluetooth, so the conversion runs while Bluetooth starts up.
  startProbeConversion();
  setUpBle();
  const int16_t probeCenti = readProbe();
  Serial.printf("temperature probe: %.2f\n", probeCenti / 100.0);
  wakeCycle(probeCenti);
  const int8_t outside = readOutsideTemperature();
  if (outside != NO_TEMPERATURE) {
    Serial.printf("outside temperature: %d\n", outside);
  }
  Serial.println("sleeping\n");
  // Deep sleep would cut off text still being sent.
  Serial.flush();
  esp_sleep_enable_timer_wakeup(SLEEP_US);
  esp_deep_sleep_start();
}

// Not reached: setup() ends in deep sleep, and each wake starts setup() again.
void loop() {}
