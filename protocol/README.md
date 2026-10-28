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

1. The node sleeps in deep sleep for 60 s, then wakes on a timer.
2. It measures the battery voltage once and sets the characteristic values.
3. It advertises with a 100 ms interval for at most 10 s.
4. Home Assistant connects, reads the characteristics and disconnects.
5. The node goes back to deep sleep when Home Assistant disconnects, when no
   connection comes within 10 s, or when a connection lasts longer than 10 s.

## Characteristics

Values are integers with a fixed scale. Multi-byte values are little-endian.

| Counter | Name | Properties | Format |
|---|---|---|---|
| `0002` | info | read | 2 bytes, see below |
| `0003` | battery voltage | read | `uint16`, millivolts |

Info:

| Byte | Content |
|---|---|
| 0 | protocol version, `uint8`, currently `1` |
| 1 | firmware variant: `1` = Arduino C++, `2` = MicroPython |

Examples: a battery voltage of 4112 mV is sent as the bytes `10 10`.
A MicroPython node running protocol version 1 sends info as `01 02`.
