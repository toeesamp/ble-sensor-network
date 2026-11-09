"""Driver for the DEPG0213BN e-paper display (SSD1680 controller)."""

import select
import time

import framebuf
from machine import Pin

# The controller's memory is 128 x 250 pixels; 122 x 250 of them are visible.
_RAM_WIDTH = 128
_HEIGHT = 250

_BUSY_TIMEOUT_MS = 10_000

# On the ESP32, time.sleep_ms() keeps the CPU running through the last 10 ms
# of every sleep, so a 10 ms sleep never lets it idle. A poll with nothing
# registered waits until the timeout and lets the CPU idle meanwhile.
_poller = select.poll()


def _sleep_ms(ms):
    _poller.poll(ms)


# The panel's built-in partial refresh waveform does not change any pixels, so
# partial refresh loads this one, and the voltages in show_partial(). Both are
# from the Waveshare team's epd2in13_V3.py
# (https://github.com/waveshareteam/e-Paper), under this license:
#
# Permission is hereby granted, free of charge, to any person obtaining a copy
# of this software and associated documnetation files (the "Software"), to deal
# in the Software without restriction, including without limitation the rights
# to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
# copies of the Software, and to permit persons to  whom the Software is
# furished to do so, subject to the following conditions:
#
# The above copyright notice and this permission notice shall be included in
# all copies or substantial portions of the Software.
#
# THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
# IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
# FITNESS OR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
# AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
# LIABILITY WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
# OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN
# THE SOFTWARE.
# fmt: off
_PARTIAL_WAVEFORM = bytes(
    (
        # Voltage steps
        0x00, 0x40, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
        0x80, 0x80, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
        0x40, 0x40, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
        0x00, 0x80, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
        0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
        # Phase lengths and repeat counts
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
        # Frame rate
        0x22, 0x22, 0x22, 0x22, 0x22, 0x22,
        0x00, 0x00, 0x00,
    )
)
# fmt: on

WHITE = 1
BLACK = 0


class EPD(framebuf.FrameBuffer):
    """Draw into this framebuffer, then call show() or show_partial(), and sleep()."""

    def __init__(self, spi, cs, dc, rst, busy):
        self._spi = spi
        self._cs = Pin(cs, Pin.OUT, value=1)
        self._dc = Pin(dc, Pin.OUT, value=0)
        self._rst = Pin(rst, Pin.OUT, value=1)
        # No pull: GPIO4's default pull-down would draw ~80 µA through the whole
        # deep sleep, as the display keeps BUSY high while it sleeps.
        self._busy = Pin(busy, Pin.IN, pull=None)
        self.buffer = bytearray(_RAM_WIDTH * _HEIGHT // 8)
        super().__init__(self.buffer, _RAM_WIDTH, _HEIGHT, framebuf.MONO_HLSB)

    def _command(self, command, data=None):
        self._cs(0)
        self._dc(0)
        self._spi.write(bytes([command]))
        if data:
            self._dc(1)
            self._spi.write(data)
        self._cs(1)

    def _wait_idle(self):
        start = time.ticks_ms()
        while self._busy.value():
            if time.ticks_diff(time.ticks_ms(), start) > _BUSY_TIMEOUT_MS:
                raise OSError("display busy timeout")
            _sleep_ms(10)

    def _start(self):
        # A hardware reset also wakes the panel from deep sleep.
        self._rst(0)
        _sleep_ms(10)
        self._rst(1)
        _sleep_ms(10)
        self._command(0x12)  # software reset
        self._wait_idle()
        self._command(0x01, b"\x27\x01\x00")  # driver output: 296 gate lines (default)
        self._command(0x11, b"\x03")  # data entry: X and Y increment
        self._command(0x3C, b"\x05")  # border waveform
        self._command(0x21, b"\x00\x80")  # display update control: source outputs
        self._command(0x18, b"\x80")  # internal temperature sensor
        self._command(0x44, b"\x00\x0f")  # RAM X range: bytes 0-15
        self._command(0x45, b"\x00\x00\xf9\x00")  # RAM Y range: rows 0-249

    def _write_ram(self, command, buffer):
        self._command(0x4E, b"\x00")  # RAM X counter
        self._command(0x4F, b"\x00\x00")  # RAM Y counter
        self._command(command, buffer)

    def _update(self, mode):
        self._command(0x22, bytes([mode]))
        self._command(0x20)  # start the update
        self._wait_idle()

    def show(self):
        """Send the buffer and do a full refresh (about 3.7 s)."""
        self._start()
        self._write_ram(0x24, self.buffer)  # write the image
        self._update(0xF7)  # full update, panel powers on and off

    def show_partial(self, old_image):
        """Send the buffer and do a partial refresh (about 0.7 s).

        old_image is what the display shows now; only the pixels that differ
        from it change.
        """
        self._start()
        self._write_ram(0x26, old_image)  # the image shown now
        self._write_ram(0x24, self.buffer)  # the new image
        self._command(0x32, _PARTIAL_WAVEFORM)
        self._command(0x3F, b"\x22")  # end option
        self._command(0x03, b"\x17")  # gate voltage
        self._command(0x04, b"\x41\x00\x32")  # source voltages
        self._command(0x2C, b"\x36")  # VCOM
        self._update(0xCF)  # partial update with the loaded waveform, power on and off

    def sleep(self):
        """Put the panel into deep sleep; the image stays visible."""
        self._command(0x10, b"\x01")
