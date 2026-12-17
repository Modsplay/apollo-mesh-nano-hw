# MeshCore → Apollo3 port roadmap

Run this **in parallel with the PCB**, on a RAK11721 breakout. Don't wait for Rev A boards.

**Status (2026-12-16):** the port exists in `firmware/meshcore-port/`. Milestones 2 and the build half of 4–5
are done: the companion (serial and BLE) and the repeater compile and link for the Apollo3. Nothing has run
on hardware yet; that's milestone 1 next.

MeshCore already separates its mesh and crypto core from per-board code (variants plus
target/board classes), but Apollo3 isn't one of its supported architectures today. The port is
mostly about the platform layers underneath MeshCore, not MeshCore itself.

## Platform gaps to close

| Area | What MeshCore expects | Apollo3 plan | Risk |
|---|---|---|---|
| Toolchain / build | PlatformIO env per board | **Done:** `build.py` builds MeshCore with arduino-cli and the SparkFun core, reading MeshCore's own `platformio.ini` | Resolved (a real PlatformIO platform would still help upstreaming) |
| Radio | RadioLib SX1262 wrapper | Same RadioLib driver; pins in `platformio.ini`. Proven by `lora_ping` | Low |
| BLE companion | BLE UART service used by the phone app | **Built:** `helpers/apollo3/SerialBLEInterface` on ArduinoBLE (Cordio), encrypted + bonded, PIN pairing via `arduinoble-passkey.patch` (host-tested) | **Medium**: not yet paired with a real phone; MTU unverified |
| Storage | A filesystem for identity keys, contacts and channels | **Built:** `InternalFS` (LittleFS 1.7) on 120 KB of internal flash via the AmbiqSuite ROM helpers, same API as nRF52/STM32 | Medium until tested on hardware |
| RNG | Hardware entropy for key generation | Apollo3 has no TRNG. Keys come from MeshCore's `RadioNoiseListener` (SX1262 noise), as on other boards | Medium (security-relevant, so review it) |
| RTC / clock | Millisecond timer + RTC for message timestamps | `VolatileRTCClock`; time set from the phone app | Low |
| Board class | `mesh::MainBoard` (battery mV, reboot, startup reason, TX hooks) | **Built:** `Apollo3Board` + `ApolloNanoBoard` in `firmware/meshcore-port/` | Low |
| Firmware update | UF2/DFU on nRF | SWD for development. Later: the Apollo3 secure bootloader over UART, then BLE OTA | Medium |
| Sleep | nRF52 sleeps until an interrupt; others mostly busy-wait | **Built:** `helpers/apollo3/Apollo3Sleep`, WFI idle hook + `board.sleep()` woken by DIO1/serial/BLE. Deep sleep needs the core rebuilt with `MBED_TICKLESS` | Medium |

## Milestones

1. **Radio up**: `lora_ping` sends and receives against a MeshCore node on the US preset. (Proves pins, TCXO and RF switch.)
2. **Builds**: the MeshCore `simple_repeater` example compiles for Apollo3 (no BLE; the simplest target).
3. **Repeater interop**: the Apollo repeater forwards traffic between two stock MeshCore nodes.
4. **Storage + identity**: keys survive a reboot; contacts persist.
5. **Companion**: `companion_radio` over BLE pairs with the MeshCore phone app and sends/receives DMs and channel messages.
6. **Power pass**: deep sleep between packets, BLE advertising backoff, adaptive TX power. Measure against `power_budget.py`.
7. **Benchmark**: side-by-side current and range against an nRF52840 node with the same SX1262 settings.
8. **Upstream**: open a PR adding the Apollo3 platform and the `apollo_mesh_nano` variant to MeshCore.

## Low-power firmware ideas (after interop works)

- Interrupt-driven main loop, so the MCU sleeps until DIO1 fires.
- SX1262 RX duty-cycle mode (`SetRxDutyCycle`), timed against MeshCore's preamble length. This only works if senders use long enough preambles, so it changes the protocol. Prototype it, then propose it upstream.
- Mailbox mode: a mains-powered repeater holds messages for a sleeping wearable.
- BLE: slow advertising when disconnected; drop the connection when the phone is idle.
- Reduce TX power automatically when neighbours are heard with high SNR.
