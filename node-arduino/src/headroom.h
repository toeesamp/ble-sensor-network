// Heap readings for the resource headroom comparison, at the same points of
// the wake as measurements/headroom_micropython.py. Only built with
// MEASURE_HEADROOM (the t5_headroom environment); otherwise the calls do
// nothing.

#pragma once

#include <Arduino.h>

#ifdef MEASURE_HEADROOM

#include <esp_heap_caps.h>

// The data capable heap, as MicroPython's esp32.idf_heap_info(HEAP_DATA).
inline void printHeap(const char* point) {
  Serial.printf(
      "%-28s | heap free %6u, lowest since boot %6u, largest block %6u\n",
      point, static_cast<unsigned>(heap_caps_get_free_size(MALLOC_CAP_8BIT)),
      static_cast<unsigned>(heap_caps_get_minimum_free_size(MALLOC_CAP_8BIT)),
      static_cast<unsigned>(heap_caps_get_largest_free_block(MALLOC_CAP_8BIT)));
}

#else

inline void printHeap(const char*) {}

#endif
