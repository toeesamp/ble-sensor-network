# Protocol

BLE protocol between the Home Assistant integration and the node firmwares.

## UUIDs

Base UUID:

```
ff92xxxx-0445-4d1d-9252-a464832d847b
```

`xxxx` is a counter: `0001` is the service, characteristics start from `0002`.

| UUID | Use |
|---|---|
| `ff920001-0445-4d1d-9252-a464832d847b` | service |
| `ff920002-0445-4d1d-9252-a464832d847b` | info characteristic |
| `ff920003-0445-4d1d-9252-a464832d847b` | battery voltage characteristic |
| `ff920004-0445-4d1d-9252-a464832d847b` | outside temperature characteristic |
| `ff920005-0445-4d1d-9252-a464832d847b` | temperature probe characteristic |
| `ff920006-0445-4d1d-9252-a464832d847b` | done characteristic |

All nodes use the same UUIDs. A node is identified by its BLE address.

UUIDs are written in lowercase. Over the air a 128-bit UUID is sent with its
bytes reversed, so the service UUID goes out as:

```
7b 84 2d 83 64 a4 52 92 1d 4d 45 04 01 00 92 ff
```

## Advertising

1. The service UUID is in the advertisement packet (AD type `0x07`, complete
   list of 128-bit service UUIDs). Home Assistant finds nodes by it.
2. Advertising is connectable (`ADV_IND`). Home Assistant connects on every
   wake.
3. The device name is in the scan response (AD type `0x09`, complete local
   name), not in the advertisement packet.
4. The node uses the chip's public BLE address, never a random or private one.
   Home Assistant uses the address as the node's ID.

Advertisement packet (31 bytes):

| Bytes | AD type | Content |
|---|---|---|
| 3 | `0x01` flags | `0x06` |
| 18 | `0x07` 128-bit service UUIDs | service UUID |
| 10 | | unused |

Scan response:

| Bytes | AD type | Content |
|---|---|---|
| 10 | `0x09` local name | `BLE Node` |

The scan response only reaches scanners that scan actively.

## Wake cycle

The times below are development values.

1. The node sleeps in deep sleep for 60 s plus a random 0–1 s, then wakes on
   a timer. The random part keeps the wakes from lining up with Home
   Assistant's periodic work (such as its Bluetooth stack's once-a-second
   tick) or with other nodes' wakes.
2. It measures the battery voltage and the temperature probe once and sets
   the characteristic values.
3. It advertises with a 100 ms interval for at most 10 s.
4. Home Assistant connects, reads the characteristics, writes the outside
   temperature and then writes done.
5. When done is written, the node ends the connection. The advertising and
   connection also end when Home Assistant disconnects, when no connection
   comes within 10 s, or when a connection lasts longer than 10 s.
6. If a shown temperature changed, the node redraws the display.
7. The node goes back to deep sleep.

## Display

Both firmwares draw the same layout. Changing the layout does not change the
protocol version.

- Landscape, 250 × 122 visible pixels, black on white.
- Two lines, centred, each 32 px tall: the temperature probe on top in tenths
  of °C, e.g. `21.3°C`, and the outside temperature below in whole °C, e.g.
  `-3°C`. `--` for no value.
- The temperature probe value is rounded to the nearest tenth, halves away
  from zero (21.25 → 21.3, −2.25 → −2.3).
- The node redraws only when a shown value differs from the last one it drew.
  If Home Assistant wrote nothing, the outside line keeps the last value drawn,
  or `--` if there is none yet.
- Redraws use partial refresh, with the waveform and voltages of Waveshare's
  `epd2in13_V3` driver. After 9 partial refreshes, or when the node does not
  know what the display shows (e.g. after power-on), the next redraw is a full
  refresh. Then the panel is put into deep sleep (command `0x10`).

## Characteristics

Values are integers with a fixed scale. Multi-byte values are little-endian.

| Counter | Name | Properties | Format |
|---|---|---|---|
| `0002` | info | read | 2 bytes, see below |
| `0003` | battery voltage | read | `uint16`, millivolts |
| `0004` | outside temperature | write | `int8`, whole °C; `0x80` = no value |
| `0005` | temperature probe | read | `int16`, 0.01 °C; `0x8000` = no value |
| `0006` | done | write without response | 1 byte, `01` |

Info:

| Byte | Content |
|---|---|
| 0 | protocol version, `uint8`, currently `4` |
| 1 | firmware variant: `1` = Arduino C++, `2` = MicroPython |

Outside temperature is written with a write request (with response). Home
Assistant writes it on every connection; if no weather source is configured,
it does not write. `0x80` means the weather source has no value; the node
shows `--`.

Done is written last on every connection, with a write command (without
response). The node ignores its value and ends the connection, so it does not
wait for Home Assistant to disconnect. Home Assistant does not write done to a
node with another protocol version, or after a failed read; then it
disconnects itself.

The temperature probe is a DS18B20 read at 10-bit resolution (0.25 °C steps).
`0x8000` means the probe is missing or the read failed; the node shows `--`.

Examples: a battery voltage of 4112 mV is sent as the bytes `10 10`.
A MicroPython node running protocol version 4 sends info as `04 02`.
An outside temperature of −3 °C is written as `fd`.
A temperature probe value of 21.25 °C is sent as `4d 08`.
