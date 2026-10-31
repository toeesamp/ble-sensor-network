// Phase markers for the energy measurements: each pin is high while its phase
// runs, and the PPK2's digital inputs record the pins with the current. Only
// built with MEASURE_PHASES (the t5_measure environment); otherwise the calls
// do nothing.

#pragma once

#include <Arduino.h>

enum class Phase : uint8_t { Setup, Advertising, Connected, Drawing, Refresh };

#ifdef MEASURE_PHASES

// One pin per phase, in the order above, to the PPK2's D0-D4.
constexpr uint8_t PHASE_PINS[] = {25, 26, 27, 33, 21};

inline void setUpPhaseMarkers() {
  for (const uint8_t pin : PHASE_PINS) {
    pinMode(pin, OUTPUT);
    digitalWrite(pin, LOW);
  }
}

inline void markPhase(Phase phase, bool running) {
  digitalWrite(PHASE_PINS[uint8_t(phase)], running ? HIGH : LOW);
}

#else

inline void setUpPhaseMarkers() {}
inline void markPhase(Phase, bool) {}

#endif
