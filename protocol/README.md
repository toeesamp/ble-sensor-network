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
| 2 + name | `0x09` local name | device name |

The scan response only reaches scanners that scan actively.
