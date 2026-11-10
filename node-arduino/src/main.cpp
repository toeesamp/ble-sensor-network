// BLE sensor node firmware (Arduino C++). Protocol: protocol/README.md.

#include <Arduino.h>
#include <DallasTemperature.h>
#include <NimBLEDevice.h>
#include <OneWire.h>
#include <driver/rtc_io.h>

#include <cstdlib>
#include <cstring>

#include "epd.h"
#include "font8x8.h"
#include "headroom.h"
#include "phases.h"

constexpr char SERVICE_UUID[] = "ff920001-0445-4d1d-9252-a464832d847b";
constexpr char INFO_UUID[] = "ff920002-0445-4d1d-9252-a464832d847b";
constexpr char BATTERY_UUID[] = "ff920003-0445-4d1d-9252-a464832d847b";
constexpr char OUTSIDE_TEMPERATURE_UUID[] = "ff920004-0445-4d1d-9252-a464832d847b";
constexpr char TEMPERATURE_PROBE_UUID[] = "ff920005-0445-4d1d-9252-a464832d847b";
constexpr char DONE_UUID[] = "ff920006-0445-4d1d-9252-a464832d847b";

constexpr uint8_t PROTOCOL_VERSION = 4;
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

// E-paper display pins on the LilyGO T5 V2.3.1
constexpr int8_t EPD_SCK = 18;
constexpr int8_t EPD_MOSI = 23;
constexpr uint8_t EPD_CS = 5;
constexpr uint8_t EPD_DC = 17;
constexpr uint8_t EPD_RST = 16;
constexpr uint8_t EPD_BUSY = 4;

// Landscape screen; the display's memory is portrait.
constexpr int SCREEN_WIDTH = 250;
constexpr int SCREEN_HEIGHT = 122;

// Each pixel of the 8x8 font is drawn as a block of this size.
constexpr int TEXT_SCALE = 4;

// The 8x8 font has no degree sign, so it is drawn from these rows.
constexpr uint8_t DEGREE_GLYPH[] = {0x30, 0x48, 0x48, 0x30, 0x00, 0x00, 0x00, 0x00};

// A full refresh after this many partial ones clears the ghosting. The
// measurement build does it more often, so full-refresh wakes come up sooner.
#ifdef MEASURE_PHASES
constexpr uint8_t PARTIAL_REFRESHES_PER_FULL = 4;
#else
constexpr uint8_t PARTIAL_REFRESHES_PER_FULL = 9;
#endif

constexpr uint16_t ADV_INTERVAL = 160;  // 100 ms in units of 0.625 ms
constexpr uint32_t ADV_TIMEOUT_MS = 10'000;
constexpr uint32_t CONNECTION_TIMEOUT_MS = 10'000;
constexpr uint64_t SLEEP_US = 60'000'000ULL;
// Up to this much is added to each sleep at random, so that the wakes do not
// line up with Home Assistant's periodic work (such as its Bluetooth stack's
// once-a-second tick) or with other nodes' wakes. With a fixed period, a wake
// would always meet such work at the same point, or drift past it at a rate
// that depends on how long the wake itself takes.
constexpr uint32_t SLEEP_JITTER_US = 1'000'000;

// What the display shows. RTC memory survives deep sleep and is set to these
// initial values at power-on, when what the display shows is unknown.
struct Shown {
  bool valid;
  int16_t probeTenths;  // 0.1 °C
  int8_t outside;       // °C
  uint8_t partialCount;  // partial refreshes since the last full one
};
RTC_DATA_ATTR Shown shown = {false, NO_TEMPERATURE_PROBE, NO_TEMPERATURE, 0};

OneWire oneWire(PROBE_PIN);
DallasTemperature probe(&oneWire);
DeviceAddress probeAddress;
bool probeFound = false;
unsigned long probeStarted;

// Globals, because two 4000-byte images would not fit on the stack.
Epd display(EPD_SCK, EPD_MOSI, EPD_CS, EPD_DC, EPD_RST, EPD_BUSY);
uint8_t oldImage[Epd::BUFFER_SIZE];

NimBLECharacteristic* infoChar;
NimBLECharacteristic* batteryChar;
NimBLECharacteristic* outsideTemperatureChar;
NimBLECharacteristic* temperatureProbeChar;

// Set by NimBLE's own task, read by the wake cycle.
volatile bool connected = false;
volatile bool disconnected = false;

class ServerCallbacks : public NimBLEServerCallbacks {
  void onConnect(NimBLEServer* server, NimBLEConnInfo& connInfo) override {
    markPhase(Phase::Advertising, false);
    markPhase(Phase::Connected, true);
    connected = true;
  }

  void onDisconnect(NimBLEServer* server, NimBLEConnInfo& connInfo,
                    int reason) override {
    markPhase(Phase::Connected, false);
    disconnected = true;
  }
};

class DoneCallbacks : public NimBLECharacteristicCallbacks {
  // Home Assistant is done: end the connection without waiting for it.
  void onWrite(NimBLECharacteristic* characteristic,
               NimBLEConnInfo& connInfo) override {
    NimBLEDevice::getServer()->disconnect(connInfo);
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
  NimBLECharacteristic* doneChar =
      service->createCharacteristic(DONE_UUID, NIMBLE_PROPERTY::WRITE_NR);
  doneChar->setCallbacks(new DoneCallbacks());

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

// Round 0.01 °C to tenths, halves away from zero.
int16_t roundToTenths(int16_t centi) {
  const int16_t tenths = (abs(centi) + 5) / 10;
  return centi >= 0 ? tenths : -tenths;
}

void probeText(int16_t tenths, char* text, size_t size) {
  if (tenths == NO_TEMPERATURE_PROBE) {
    snprintf(text, size, "--");
    return;
  }
  snprintf(text, size, "%s%d.%d°C", tenths < 0 ? "-" : "", abs(tenths) / 10,
           abs(tenths) % 10);
}

void outsideText(int8_t celsius, char* text, size_t size) {
  if (celsius == NO_TEMPERATURE) {
    snprintf(text, size, "--");
    return;
  }
  snprintf(text, size, "%d°C", celsius);
}

// "°" is two bytes in UTF-8 (C2 B0); the text is otherwise ASCII.
constexpr char DEGREE_FIRST_BYTE = '\xC2';
constexpr char DEGREE_SECOND_BYTE = '\xB0';

// Whether pixel (gx, gy) of a character's 8x8 glyph is set.
bool glyphPixel(char c, int gx, int gy) {
  if (c == DEGREE_SECOND_BYTE) {
    return (DEGREE_GLYPH[gy] >> (7 - gx)) & 1;
  }
  // Like framebuf.text(): other characters become character 127.
  if (c < 32 || c > 127) {
    c = 127;
  }
  // One byte per column, the top pixel in the lowest bit.
  return (font_petme128_8x8[(c - 32) * 8 + gx] >> gy) & 1;
}

// Draw text centred horizontally on the landscape screen.
void drawLargeText(const char* text, int top) {
  int glyphs = 0;
  for (const char* p = text; *p; p++) {
    if (*p != DEGREE_FIRST_BYTE) {
      glyphs++;
    }
  }
  const int charSize = 8 * TEXT_SCALE;
  const int left = (SCREEN_WIDTH - glyphs * charSize) / 2;
  int i = 0;
  for (const char* p = text; *p; p++) {
    if (*p == DEGREE_FIRST_BYTE) {
      continue;
    }
    for (int gy = 0; gy < 8; gy++) {
      for (int gx = 0; gx < 8; gx++) {
        if (glyphPixel(*p, gx, gy)) {
          const int x = left + (i * 8 + gx) * TEXT_SCALE;
          const int y = top + gy * TEXT_SCALE;
          // Landscape (x, y) is (y, 249 - x) in the display's memory.
          display.fillRect(y, SCREEN_WIDTH - x - TEXT_SCALE, TEXT_SCALE,
                           TEXT_SCALE, Epd::BLACK);
        }
      }
    }
    i++;
  }
}

void drawTemperatures(int16_t probeTenths, int8_t outside) {
  char probeLine[16];
  char outsideLine[16];
  probeText(probeTenths, probeLine, sizeof(probeLine));
  outsideText(outside, outsideLine, sizeof(outsideLine));
  display.fill(Epd::WHITE);
  // Two lines with equal space above, between and below them.
  const int lineHeight = 8 * TEXT_SCALE;
  const int space = (SCREEN_HEIGHT - 2 * lineHeight) / 3;
  drawLargeText(probeLine, space);
  drawLargeText(outsideLine, 2 * space + lineHeight);
}

// Returns false if Home Assistant wrote nothing during this wake.
bool readOutsideTemperature(int8_t& outside) {
  const NimBLEAttValue value = outsideTemperatureChar->getValue();
  if (value.size() != 1) {
    return false;
  }
  outside = int8_t(value.data()[0]);
  return true;
}

void showTemperatures(int16_t probeCenti) {
  int8_t outside;
  if (!readOutsideTemperature(outside)) {
    Serial.println("no outside temperature");
    outside = shown.valid ? shown.outside : NO_TEMPERATURE;
  }
  const int16_t probeTenths = probeCenti == NO_TEMPERATURE_PROBE
                                  ? NO_TEMPERATURE_PROBE
                                  : roundToTenths(probeCenti);
  if (shown.valid && probeTenths == shown.probeTenths &&
      outside == shown.outside) {
    Serial.println("temperatures unchanged");
    return;
  }
  char probeLine[16];
  char outsideLine[16];
  probeText(probeTenths, probeLine, sizeof(probeLine));
  outsideText(outside, outsideLine, sizeof(outsideLine));
  display.begin();
  uint8_t partialCount;
  bool ok;
  if (!shown.valid || shown.partialCount >= PARTIAL_REFRESHES_PER_FULL) {
    Serial.printf("drawing %s / %s (full refresh)\n", probeLine, outsideLine);
    markPhase(Phase::Drawing, true);
    drawTemperatures(probeTenths, outside);
    markPhase(Phase::Drawing, false);
    markPhase(Phase::Refresh, true);
    printHeap("display in use (show)");
    ok = display.show();
    partialCount = 0;
  } else {
    Serial.printf("drawing %s / %s (partial refresh)\n", probeLine,
                  outsideLine);
    markPhase(Phase::Drawing, true);
    // The panel's own memory is not reliable after deep sleep, so the
    // image it shows now is drawn again from the values in RTC memory.
    drawTemperatures(shown.probeTenths, shown.outside);
    memcpy(oldImage, display.buffer, Epd::BUFFER_SIZE);
    drawTemperatures(probeTenths, outside);
    markPhase(Phase::Drawing, false);
    markPhase(Phase::Refresh, true);
    printHeap("display in use (showPartial)");
    ok = display.showPartial(oldImage);
    partialCount = shown.partialCount + 1;
  }
  if (!ok) {
    markPhase(Phase::Refresh, false);
    Serial.println("display error: busy timeout");
    return;
  }
  display.sleep();
  markPhase(Phase::Refresh, false);
  shown = {true, probeTenths, outside, partialCount};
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

  markPhase(Phase::Setup, false);
  markPhase(Phase::Advertising, true);
  NimBLEDevice::getAdvertising()->start(ADV_TIMEOUT_MS);
  uint32_t start = millis();
  while (!connected && millis() - start < ADV_TIMEOUT_MS) {
    delay(10);
  }
  // The callbacks end these phases; this is for the timeouts.
  markPhase(Phase::Advertising, false);
  if (!connected) {
    Serial.println("timeout");
    return;
  }
  Serial.println("connected");
  start = millis();
  while (!disconnected && millis() - start < CONNECTION_TIMEOUT_MS) {
    delay(10);
  }
  markPhase(Phase::Connected, false);
  if (!disconnected) {
    Serial.println("timeout");
  }
}

void setup() {
  setUpPhaseMarkers();
  markPhase(Phase::Setup, true);
  Serial.begin(115200);
  Serial.printf("CPU clock: %lu MHz\n", static_cast<unsigned long>(getCpuFrequencyMhz()));
  // Started before Bluetooth, so the conversion runs while Bluetooth starts up.
  startProbeConversion();
  setUpBle();
  const int16_t probeCenti = readProbe();
  Serial.printf("temperature probe: %.2f\n", probeCenti / 100.0);
  printHeap("after setup");
  wakeCycle(probeCenti);
  printHeap("after connection");
  showTemperatures(probeCenti);
  printHeap("after display");
  Serial.println("sleeping\n");
  // Deep sleep would cut off text still being sent.
  Serial.flush();
  // GPIO13's default pull-down would fight the board's 10k SD card pull-up
  // through the whole sleep (~80 uA). Isolating the pin turns both off.
  rtc_gpio_isolate(GPIO_NUM_13);
  esp_sleep_enable_timer_wakeup(SLEEP_US + esp_random() % SLEEP_JITTER_US);
  esp_deep_sleep_start();
}

// Not reached: setup() ends in deep sleep, and each wake starts setup() again.
void loop() {}
