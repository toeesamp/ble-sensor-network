"""Driver for the DEPG0213BN e-paper display (SSD1680 controller)."""

import time

import framebuf
from machine import Pin

# The controller's memory is 128 x 250 pixels; 122 x 250 of them are visible.
_RAM_WIDTH = 128
_HEIGHT = 250

_BUSY_TIMEOUT_MS = 10_000

WHITE = 1
BLACK = 0


class EPD(framebuf.FrameBuffer):
    """Draw into this framebuffer, then call show() and sleep()."""

    def __init__(self, spi, cs, dc, rst, busy):
        self._spi = spi
        self._cs = Pin(cs, Pin.OUT, value=1)
        self._dc = Pin(dc, Pin.OUT, value=0)
        self._rst = Pin(rst, Pin.OUT, value=1)
        self._busy = Pin(busy, Pin.IN)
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
            time.sleep_ms(10)

    def show(self):
        """Send the buffer and do a full refresh (about 4 s)."""
        # A hardware reset also wakes the panel from deep sleep.
        self._rst(0)
        time.sleep_ms(10)
        self._rst(1)
        time.sleep_ms(10)
        self._command(0x12)  # software reset
        self._wait_idle()
        self._command(0x01, b"\x27\x01\x00")  # driver output: 296 gate lines (default)
        self._command(0x11, b"\x03")  # data entry: X and Y increment
        self._command(0x3C, b"\x05")  # border waveform
        self._command(0x21, b"\x00\x80")  # display update control: source outputs
        self._command(0x18, b"\x80")  # internal temperature sensor
        self._command(0x44, b"\x00\x0f")  # RAM X range: bytes 0-15
        self._command(0x45, b"\x00\x00\xf9\x00")  # RAM Y range: rows 0-249
        self._command(0x4E, b"\x00")  # RAM X counter
        self._command(0x4F, b"\x00\x00")  # RAM Y counter
        self._command(0x24, self.buffer)  # write the image
        self._command(0x22, b"\xf7")  # full update, panel powers on and off
        self._command(0x20)  # start the update
        self._wait_idle()

    def sleep(self):
        """Put the panel into deep sleep; the image stays visible."""
        self._command(0x10, b"\x01")
