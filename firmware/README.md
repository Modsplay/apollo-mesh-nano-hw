# Firmware

| Path | What it is |
|---|---|
| `bringup/lora_ping/` | Arduino sketch for Phase 2 bring-up: boot the Apollo3, start the SX1262, ping and receive with MeshCore's US radio settings, read the battery |
| `meshcore-port/` | **MeshCore on the Apollo3**: companion (serial or BLE) and repeater builds, see `meshcore-port/README.md` |
| `common/battery.h` | Battery logic shared by both: ADC scaling, chemistry guess, charge percentage, low-battery cut-off. Plain C++ with no hardware headers |
| `test/` | Host checks that run on any PC with g++ |

## Checks that need no hardware

```bash
make -C firmware/test
```

```bash
python3 tools/check_pinmap.py
```

- `make -C firmware/test` builds and runs the battery-logic unit tests (24 checks) and the BLE PIN-pairing
  test (383 checks; needs ArduinoBLE installed and OpenSSL's headers).
- `check_pinmap.py` checks every pin in `board_pins.h` and the MeshCore variant's build flags against the
  schematic (`hardware/rev-a/kicad/gen/design.py`), so the firmware and the board can't drift apart.

## Building for the Apollo3

Tested with arduino-cli 1.6.0, the SparkFun Apollo3 core 2.2.1 (board "Artemis Module", which maps Arduino
pin N to Apollo3 pad N; it brings its own ARM gcc 8) and RadioLib 7.8.1.

| What | Command | Flash / RAM |
|---|---|---|
| Bring-up sketch | `firmware/bringup/lora_ping/build.sh` | 155 KB / 42 KB |
| MeshCore companion, serial | `python3 firmware/meshcore-port/build.py` | 296 KB / 92 KB |
| MeshCore companion, BLE | `python3 firmware/meshcore-port/build.py --env apollo_mesh_nano_companion_ble` | 328 KB / 97 KB |
| MeshCore repeater | `python3 firmware/meshcore-port/build.py --env apollo_mesh_nano_repeater` | 297 KB / 58 KB |

Setup, once:

```bash
arduino-cli core install SparkFun:apollo3@2.2.1 --additional-urls https://raw.githubusercontent.com/sparkfun/Arduino_Apollo3/main/package_sparkfun_apollo3_index.json
```

```bash
arduino-cli lib install RadioLib@7.8.1 Crypto@0.4.0 RTClib@2.1.4 CayenneLPP@1.6.1 base64@1.3.0 "Melopero RV3028@1.2.0" ArduinoBLE@2.1.1
```

Add a serial port to either build command (`build.sh /dev/ttyUSB0`, `build.py --port /dev/ttyUSB0`) to upload as well.

Things to know:
- **Use RadioLib 7.x, not 8.x.** 8.0 changed `begin()` and the receive-interrupt API. MeshCore is on 7.8.1 too.
- **`radiolib_apollo3.h`** is force-included by both builds. The Artemis Module variant defines no global `SPI`
  object, and RadioLib's Arduino layer won't compile without one, so the header points it at the board's
  `LoraSPI` (IOM1, the SX1262's bus). The Arduino IDE can't add that flag, so use the scripts.
- `bringup/lora_ping/battery.h` is a symlink to `common/battery.h`, because Arduino only compiles files inside the
  sketch folder.

## Flashing a Rev A board

- SWD: Tag-Connect TC2030-IDC-NL footprint (J4) with a J-Link or CMSIS-DAP probe.
- Debug UART: test pads J5 (GP39 TX, GP40 RX, GND), 115200 baud. The sketch prints there once `DEBUG_SERIAL` is
  switched to the UART (see the comment at the top of `lora_ping.ino`).
- The RAK11720 ships with RAK's bootloader. Keep it if you flash over UART; SWD flashing can replace it.
