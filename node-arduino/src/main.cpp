// BLE sensor node firmware (Arduino C++). Protocol: protocol/README.md.

#include <Arduino.h>

constexpr uint64_t SLEEP_US = 60'000'000ULL;

void setup() {
  Serial.begin(115200);
  Serial.println("hello from C++");
  Serial.println("sleeping\n");
  // Deep sleep would cut off text still being sent.
  Serial.flush();
  esp_sleep_enable_timer_wakeup(SLEEP_US);
  esp_deep_sleep_start();
}

// Not reached: setup() ends in deep sleep, and each wake starts setup() again.
void loop() {}
