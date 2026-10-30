// Driver for the DEPG0213BN e-paper display (SSD1680 controller).

#pragma once

#include <Arduino.h>

#include <initializer_list>

// Draw into the buffer, then call show() or showPartial(), and sleep().
class Epd {
 public:
  // The controller's memory is 128 x 250 pixels; 122 x 250 of them are visible.
  static constexpr int WIDTH = 128;
  static constexpr int HEIGHT = 250;
  static constexpr size_t BUFFER_SIZE = WIDTH * HEIGHT / 8;

  static constexpr uint8_t WHITE = 1;
  static constexpr uint8_t BLACK = 0;

  Epd(int8_t sck, int8_t mosi, uint8_t cs, uint8_t dc, uint8_t rst,
      uint8_t busy);

  // Sets up the pins and SPI; call before showing anything.
  void begin();

  void fill(uint8_t color);
  void fillRect(int x, int y, int w, int h, uint8_t color);

  // Send the buffer and do a full refresh (about 3.7 s). False if the
  // display stays busy too long.
  bool show();
  // Send the buffer and do a partial refresh (about 0.7 s). oldImage is what
  // the display shows now; only the pixels that differ from it change.
  bool showPartial(const uint8_t* oldImage);
  // Put the panel into deep sleep; the image stays visible.
  void sleep();

  // One bit per pixel, a row of 128 pixels is 16 bytes, leftmost pixel in
  // the highest bit (MicroPython's MONO_HLSB).
  uint8_t buffer[BUFFER_SIZE];

 private:
  bool start();
  void writeRam(uint8_t command, const uint8_t* data);
  bool update(uint8_t mode);
  void command(uint8_t command, const uint8_t* data = nullptr, size_t size = 0);
  void command(uint8_t command, std::initializer_list<uint8_t> data);
  bool waitIdle();

  int8_t sck_;
  int8_t mosi_;
  uint8_t cs_;
  uint8_t dc_;
  uint8_t rst_;
  uint8_t busy_;
};
