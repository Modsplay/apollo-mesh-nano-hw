# MeshCore on the Apollo3 (Apollo Mesh Nano)

MeshCore's companion and repeater firmware, built for the RAK11720's Apollo3 Blue. MeshCore doesn't
support the Apollo3 yet. This folder adds it as a new platform, `APOLLO3_PLATFORM`, next to nRF52, ESP32,
RP2040 and STM32, in a form that can go upstream as a pull request.

**Status:** all three firmware builds compile and link. None has run on hardware yet.

| Build (`--env`) | What it is | Flash | RAM |
|---|---|---|---|
| `apollo_mesh_nano_companion_serial` (default) | Companion over the debug UART (J5, 115200 baud) | 296 KB | 92 KB |
| `apollo_mesh_nano_companion_ble` | Companion over BLE, for the phone app (pairing needs the PIN) | 328 KB | 97 KB |
| `apollo_mesh_nano_repeater` | Repeater | 297 KB | 58 KB |

## Build

Needs arduino-cli with the SparkFun Apollo3 core 2.2.1 and MeshCore's libraries (setup in `../README.md`).

```bash
python3 firmware/meshcore-port/build.py
```

```bash
python3 firmware/meshcore-port/build.py --env apollo_mesh_nano_companion_ble
```

The image lands in `.build/out/<env>.bin`. Add `--port /dev/ttyUSB0` to upload, or `--meshcore PATH` to build
your own MeshCore checkout instead of the pinned one.

What `build.py` does:
1. Fetches MeshCore at the commit in `MESHCORE_COMMIT` into `~/.cache/apollo-mesh-nano/meshcore`.
2. Copies it to `.build/`, applies `meshcore.patch` and adds this folder's `src/` and `variants/`.
3. Reads the build flags and source filter from MeshCore's `platformio.ini` and the variant's, as PlatformIO
   would.
4. Compiles with arduino-cli, then checks the image ends below the filesystem.

There's no Apollo3 PlatformIO platform, so `build.py` stands in for one. The variant's `platformio.ini` is
written in MeshCore's format, so it can move into a MeshCore fork as it is.

## What the port adds

| File | Purpose |
|---|---|
| `src/helpers/apollo3/InternalFileSystem.*` | LittleFS on internal flash, 120 KB at 0xE0000–0xFDFFF, through the AmbiqSuite flash ROM helpers. Same `InternalFS` interface as nRF52/STM32, so MeshCore's DataStore and IdentityStore work unchanged |
| `src/helpers/apollo3/Apollo3Board.h` | Generic `mesh::MainBoard` for the Apollo3: reset reason, software reboot, `sleep()` |
| `src/helpers/apollo3/Apollo3Sleep.*` | Idle sleep: the CPU sleeps (WFI) whenever MeshCore has nothing to do, and wakes on the radio's DIO1, serial or BLE input |
| `src/helpers/apollo3/SerialBLEInterface.*` | Companion over BLE: ArduinoBLE on the core's Cordio stack, Nordic UART service, PIN pairing, bonds stored in InternalFS |
| `variants/apollo_mesh_nano/` | Board class (pins, battery, TX LED, `Serial` moved to the RAK11720's UART pads 39/40), radio/clock/sensors objects, build settings |
| `meshcore.patch` | Small changes to MeshCore itself (54 lines added, 35 removed, in 14 files) |
| `arduinoble-passkey.patch` | Adds PIN (static passkey) pairing to ArduinoBLE 2.1.1, which only had numeric comparison |

The patch:
- **Filesystem switches:** adds `APOLLO3_PLATFORM` to each `NRF52_PLATFORM || STM32_PLATFORM` switch. These all
  choose the InternalFS API.
- **`main.cpp` and the SX1262 setup:** an Apollo3 branch in each. The companion's `main.cpp` selects the BLE
  interface. `CustomSX1262::std_init` starts the SPI port without re-pinning it: mbed fixes the pins when the
  SPI object is created.
- **`printf`:** `RegionMap.cpp` writes with `print()` instead of `Stream::printf()`, which this core lacks, and
  MeshCore's LittleFS `File` gains a `printf()` on Apollo3.
- **Sleep:** the companion and repeater loops call `board.sleep(0)` on Apollo3 as they do on nRF52.

Workarounds for the SparkFun core in `build.py` / the variant:
- **No global `SPI` object** on the Artemis Module variant:
  - `radiolib_apollo3.h` (force-included) points RadioLib at the LoRa SPI port.
  - `SPI_INTERFACES_COUNT=0` tells Adafruit BusIO there's none.
- **LittleFS twice:** the core's mbed-os archive already contains LittleFS 1.7, the same version as MeshCore's
  copy, so the build links that one instead of compiling MeshCore's.
- **BusIO `write(0)`:** BusIO calls `Wire.write(0)`, which is ambiguous on this core. The build uses a copy
  with a `(uint8_t)` cast.

## BLE pairing with the PIN

The phone has to type the node's PIN to pair, as on MeshCore's nRF52 boards. The PIN is `BLE_PIN_CODE`
(123456) unless it's changed from the app. Upstream ArduinoBLE can only pair by numeric comparison, which on a
board with no screen means accepting every phone. `build.py` therefore builds a copy of ArduinoBLE 2.1.1 with
`arduinoble-passkey.patch` applied (215 lines added). The patch adds LE Secure Connections passkey entry on the
node's side:
- The node reports itself as DisplayOnly, so the phone asks the user for the PIN.
- Pairing runs 20 commit-and-reveal rounds, one per bit of the PIN (`utility/PasskeyEntry.cpp`). A wrong PIN
  fails at the first bit that differs, with SMP error 0x04.
- The final DHKey check uses the PIN, and is refused unless all 20 rounds passed.
- Pairings that would fall back to Just Works are refused with SMP error 0x03. That covers centrals that can't
  type a PIN, and legacy (non-Secure Connections) pairing.
- The API is `BLE.setStaticPasskey(pin)`, and `-1` restores upstream behaviour.

A PIN of 0, MeshCore's "no PIN" setting, keeps Just Works pairing: the link is encrypted, but anyone in range
can pair. Phones that were already bonded reconnect without the PIN, as on the nRF52.

`make -C firmware/test` checks the pairing logic on the host. It runs the patched code and ArduinoBLE's own AES
helpers against a phone side written separately from the spec on OpenSSL. It covers the spec's sample values
for f4 and f6, all 20 rounds for several PINs, each single-bit wrong PIN, out-of-order messages and which
phones are allowed to pair.

## Known gaps, in order of importance

1. **BLE pairing is only tested on the host.** The PIN pairing passes its host test, but it hasn't paired
   with a real phone yet. Try Android and iOS: both should report KeyboardDisplay and ask for the PIN.
2. **BLE MTU depends on the Apollo3 controller.** ArduinoBLE caps the ATT MTU at the controller's ACL buffer
   size. MeshCore frames need 179 bytes. The interface drops larger frames rather than truncating them, but if
   the controller reports a small buffer, the phone app won't work until that's raised. Check on hardware first.
3. **Nothing has run on hardware.** To check on a RAK11721:
   - radio settings (TCXO 1.8 V, DIO2 as RF switch: confirm with `lora_ping` first)
   - flash writes while the radio and BLE are running
   - `Serial` on pads 39/40
   - the image is linked at 0x10000 (the SparkFun bootloader's layout); the RAK11720 ships with RAK's
     bootloader, so confirm where it expects the app, or replace it over SWD
4. **Sleep is light sleep only.** See "Power" below. Deep sleep needs a rebuilt core.
5. **No firmware update over the air.** Flash over SWD (J4) or the UART bootloader.

## Power

The SparkFun core's mbed-os is built without sleep support (no `DEVICE_SLEEP`, no `MBED_TICKLESS`). Its RTOS idle
thread spins, and Arduino's `loop()` never blocks, so out of the box the CPU runs flat out all the time.
`Apollo3Sleep.cpp` fixes this in two parts:
- **Idle hook:** an RTOS idle hook runs `am_hal_sysctrl_sleep(NORMAL)` (WFI) whenever every thread is blocked.
  That includes `delay()` and the BLE stack's waits.
- **`board.sleep()`:** when MeshCore has no pending work, `board.sleep()` blocks the main loop in 1 ms steps.
  It returns at once if the SX1262 raises DIO1, the serial port has input, or the BLE link has events or
  queued frames. Otherwise it returns after 10 ms (`APOLLO3_IDLE_SLEEP_MS`), so MeshCore's timers run at most
  10 ms late. DIO1 is read straight from the pad register, because `digitalRead()` would reconfigure the pin
  RadioLib's interrupt is on.

Which builds sleep:
- **Companions:** always, like nRF52.
- **Repeater:** only with `powersaving on` (MeshCore's CLI setting, off by default), again like nRF52.

**Only light sleep.** The core clock stops between interrupts, but the 1 kHz RTOS tick still wakes it every
millisecond. Deep sleep would also stop SysTick, which this core uses as the RTOS tick, so the RTOS clock
would stall. Getting to the µA range needs the core rebuilt with `MBED_TICKLESS` on the Apollo3's STIMER.

**What it saves.** In receive mode the SX1262 draws about 4.6 mA either way. The MCU saving is most of the Apollo3
core's active draw, about 0.29 mA at 48 MHz in `tools/power_budget.py`, so roughly 5% of the receive-mode total.
These are estimates, so measure on hardware. The large saving would come from the radio duty-cycling its
receiver, and from deep sleep.

## Flash map

| Range | Use |
|---|---|
| 0x00000–0x0FFFF | Bootloader (SparkFun SVL) |
| 0x10000–0xDFFFF | Firmware (832 KB; `build.py` fails if the image runs past it) |
| 0xE0000–0xFDFFF | LittleFS: identity, contacts, channels, prefs, BLE bonds |
| 0xFE000–0xFFFFF | The core's EEPROM emulation page (unused by MeshCore) |
