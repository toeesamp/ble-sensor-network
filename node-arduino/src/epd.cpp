// Driver for the DEPG0213BN e-paper display (SSD1680 controller).

#include "epd.h"

#include <SPI.h>

#include <algorithm>
#include <cstring>

namespace {

constexpr unsigned long BUSY_TIMEOUT_MS = 10'000;

// The panel's built-in partial refresh waveform does not change any pixels, so
// partial refresh loads this one, and the voltages in showPartial(). Both are
// from the Waveshare team's epd2in13_V3.py
// (https://github.com/waveshareteam/e-Paper), under this license:
//
// Permission is hereby granted, free of charge, to any person obtaining a copy
// of this software and associated documnetation files (the "Software"), to deal
// in the Software without restriction, including without limitation the rights
// to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
// copies of the Software, and to permit persons to  whom the Software is
// furished to do so, subject to the following conditions:
//
// The above copyright notice and this permission notice shall be included in
// all copies or substantial portions of the Software.
//
// THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
// IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
// FITNESS OR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
// AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
// LIABILITY WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
// OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN
// THE SOFTWARE.
const uint8_t PARTIAL_WAVEFORM[] = {
    // Voltage steps
    0x00, 0x40, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
    0x80, 0x80, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
    0x40, 0x40, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
    0x00, 0x80, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
    0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
    // Phase lengths and repeat counts
    0x14, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
    0x01, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
    0x01, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
    0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
    0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
    0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
    0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
    0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
    0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
    0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
    0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
    0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
    // Frame rate
    0x22, 0x22, 0x22, 0x22, 0x22, 0x22,
    0x00, 0x00, 0x00,
};
static_assert(sizeof(PARTIAL_WAVEFORM) == 153, "the SSD1680 takes 153 bytes");

}  // namespace

Epd::Epd(int8_t sck, int8_t mosi, uint8_t cs, uint8_t dc, uint8_t rst,
         uint8_t busy)
    : sck_(sck), mosi_(mosi), cs_(cs), dc_(dc), rst_(rst), busy_(busy) {}

void Epd::begin() {
  pinMode(cs_, OUTPUT);
  digitalWrite(cs_, HIGH);
  pinMode(dc_, OUTPUT);
  digitalWrite(dc_, LOW);
  pinMode(rst_, OUTPUT);
  digitalWrite(rst_, HIGH);
  pinMode(busy_, INPUT);
  // No MISO (the display never answers), and CS is set by command().
  SPI.begin(sck_, -1, mosi_, -1);
}

void Epd::fill(uint8_t color) {
  memset(buffer, color ? 0xFF : 0x00, BUFFER_SIZE);
}

void Epd::fillRect(int x, int y, int w, int h, uint8_t color) {
  // Clipped to the buffer, like MicroPython's framebuf.
  const int left = std::max(x, 0);
  const int right = std::min(x + w, WIDTH);
  const int top = std::max(y, 0);
  const int bottom = std::min(y + h, HEIGHT);
  for (int py = top; py < bottom; py++) {
    for (int px = left; px < right; px++) {
      uint8_t& byte = buffer[(py * WIDTH + px) / 8];
      const uint8_t bit = 0x80 >> (px % 8);
      if (color) {
        byte |= bit;
      } else {
        byte &= ~bit;
      }
    }
  }
}

void Epd::command(uint8_t command, const uint8_t* data, size_t size) {
  SPI.beginTransaction(SPISettings(4'000'000, MSBFIRST, SPI_MODE0));
  digitalWrite(cs_, LOW);
  digitalWrite(dc_, LOW);
  SPI.transfer(command);
  if (size > 0) {
    digitalWrite(dc_, HIGH);
    SPI.writeBytes(data, size);
  }
  digitalWrite(cs_, HIGH);
  SPI.endTransaction();
}

void Epd::command(uint8_t command, std::initializer_list<uint8_t> data) {
  this->command(command, data.begin(), data.size());
}

bool Epd::waitIdle() {
  const unsigned long start = millis();
  while (digitalRead(busy_) == HIGH) {
    if (millis() - start > BUSY_TIMEOUT_MS) {
      return false;
    }
    delay(10);
  }
  return true;
}

bool Epd::start() {
  // A hardware reset also wakes the panel from deep sleep.
  digitalWrite(rst_, LOW);
  delay(10);
  digitalWrite(rst_, HIGH);
  delay(10);
  command(0x12);  // software reset
  if (!waitIdle()) {
    return false;
  }
  command(0x01, {0x27, 0x01, 0x00});  // driver output: 296 gate lines (default)
  command(0x11, {0x03});              // data entry: X and Y increment
  command(0x3C, {0x05});              // border waveform
  command(0x21, {0x00, 0x80});        // display update control: source outputs
  command(0x18, {0x80});              // internal temperature sensor
  command(0x44, {0x00, 0x0F});        // RAM X range: bytes 0-15
  command(0x45, {0x00, 0x00, 0xF9, 0x00});  // RAM Y range: rows 0-249
  return true;
}

void Epd::writeRam(uint8_t command, const uint8_t* data) {
  this->command(0x4E, {0x00});        // RAM X counter
  this->command(0x4F, {0x00, 0x00});  // RAM Y counter
  this->command(command, data, BUFFER_SIZE);
}

bool Epd::update(uint8_t mode) {
  command(0x22, {mode});
  command(0x20);  // start the update
  return waitIdle();
}

bool Epd::show() {
  if (!start()) {
    return false;
  }
  writeRam(0x24, buffer);  // write the image
  return update(0xF7);     // full update, panel powers on and off
}

bool Epd::showPartial(const uint8_t* oldImage) {
  if (!start()) {
    return false;
  }
  writeRam(0x26, oldImage);  // the image shown now
  writeRam(0x24, buffer);    // the new image
  command(0x32, PARTIAL_WAVEFORM, sizeof(PARTIAL_WAVEFORM));
  command(0x3F, {0x22});              // end option
  command(0x03, {0x17});              // gate voltage
  command(0x04, {0x41, 0x00, 0x32});  // source voltages
  command(0x2C, {0x36});              // VCOM
  // Partial update with the loaded waveform, power on and off.
  return update(0xCF);
}

void Epd::sleep() {
  command(0x10, {0x01});
}
