# Apollo Mesh Nano

An open-hardware, ultra-low-power **MeshCore companion node** built on the Ambiq Apollo3 Blue
and Semtech SX1262 (via the RAKwireless **RAK11720** module).

**The goal:** cheaper than Nordic-based nodes, smaller than most of them (and well under the
WisMesh Tag's footprint), and at least as power efficient.

> Status: **Rev A, pre-schematic.** The feature set is frozen. Every number in this repo is an
> engineering target or estimate. None of it has been measured or verified on hardware yet.
> Items marked **VERIFY** need a datasheet check before they go into the schematic.

## Rev A frozen requirements

| Item | Rev A |
|---|---|
| MCU | Ambiq Apollo3 Blue (Cortex-M4F, 96 MHz max, 384 KB RAM, 1 MB flash) |
| Radio | Semtech SX1262, US 902–928 MHz, up to +22 dBm |
| Module | RAK11720, **RF-pad variant** (no MHF4 connectors) |
| PCB | 30 × 45 mm, decided (25 × 35 didn't fit with the PCB antenna, and 30 × 40 wouldn't route; see `floorplan.md`), 4 layers, 0.8 mm, 1 oz copper |
| LoRa antenna | Onboard, plus U.FL external, selected by DIP through an RF switch |
| BLE antenna | Onboard |
| Battery input | One JST-PH connector: LiPo, LiFePO₄ or 2×AA/AAA alkaline |
| Charging | USB-C via BQ25185, power-path (runs while charging) |
| Alkaline safety | Charger is **physically isolated** in alkaline mode. Hardware-enforced, firmware cannot override it |
| Regulator | TPS63900 buck-boost, 3.3 V out, ~75 nA Iq |
| Config | 6-position micro DIP switch, legend printed on silkscreen. All OFF = safe with any battery |
| GPS | None onboard. 6-pin JST-SH expansion port with switchable 3.3 V |
| Display | None |
| Debug | SWD pads, UART pads, current-measurement jumper |
| Auto battery failover | None (removed in Rev 0.4) |
| Enclosure target | 60 × 35 × 15 mm with 1,000 mAh (stretch: 48 × 32 × 12 mm with 500 mAh) |

### Engineering targets

| Target | Value |
|---|---|
| Deep sleep, radio asleep | < 10 µA |
| Continuous RX average | < 5 mA |
| Hardware cost (Rev A, excl. battery) | $25–30 |
| Runtime, 1,000 mAh LiPo, continuous RX | ~7–8 days |

## Repo layout

```
apollo-mesh-nano/
├── hardware/rev-a/
│   ├── kicad/                  ★ KiCad 8 project: 5-sheet schematic + routed board (generated; see kicad/README.md)
│   │   └── preview/            index.html: every sheet; pcb.html: board placement
│   ├── fab/                    Gerbers + drill (zip), pick-and-place, BOM, STEP: ready to upload
│   ├── schematic-spec.md       Original concept spec (superseded by kicad/)
│   ├── power-architecture.md   Universal battery input and alkaline isolation (critical path)
│   ├── pinout.md               RAK11720 pins and Apollo3 GPIO assignments
│   ├── dip-switches.md         DIP functions, circuits and silkscreen legend
│   ├── bom.csv                 Preliminary BOM with status per line
│   ├── antenna-validation.md   RF bring-up and test plan
│   └── floorplan.md            Board placement and routing, 30 × 45 mm
├── firmware/                   See firmware/README.md
│   ├── bringup/lora_ping/      Phase 2 step 1: SX1262 TX/RX ping-pong on Apollo3 (RadioLib)
│   ├── meshcore-port/          ★ MeshCore on the Apollo3: companion (serial/BLE) + repeater builds
│   ├── common/battery.h        Battery logic shared by both (unit-tested on a PC)
│   └── test/                   make -C firmware/test: battery-logic and BLE PIN-pairing tests
├── tools/check_pinmap.py       Firmware pins vs. the schematic
├── tools/power_budget.py       Runtime calculator for every battery and mode discussed
└── docs/
    ├── meshcore-port-roadmap.md
    ├── competitive-position.md
    └── open-issues.md          Blockers and unverified assumptions
```

## Development tracker (Rev A)

- [x] Freeze hardware requirements
- [x] Verify RAK11720 internal SX1262 pin assignments (from RAK datasheet, see `pinout.md`)
- [x] Verify BQ25185 supports both LiPo and LiFePO₄
- [x] Preliminary BOM
- [x] Assign firmware GPIOs (all assigned, see `pinout.md`)
- [x] Battery isolation circuit, as a design (`power-architecture.md`)
- [x] Validate regulator peak current on paper (TPS63900: > 400 mA at VIN ≥ 2.0 V)
- [x] Select antennas and footprints (AE1 TI SWRA416 PCB antenna, AE2 Johanson chip; pending tuning)
- [x] KiCad schematic, draft 1 (all 5 sheets; ERC clean in KiCad 10.0.9)
- [x] Assign all footprints (custom: RAK11720, SKY13351, TPS22916, UART pads)
- [x] PCB placement (`kicad/apollo-mesh-nano.kicad_pcb`)
- [x] PCB routing, first pass (`kicad/gen/route.py`; review RF and stitching by hand, see `floorplan.md`)
- [x] ERC / DRC on the routed board (KiCad 10.0.9: 0 ERC violations; DRC 0 violations, 0 unconnected, 0 parity)
- [x] Fabrication outputs (`hardware/rev-a/fab/`: Gerbers + drill zip, pick-and-place, BOM, STEP)
- [x] Order-ready for turnkey assembly: part numbers on every BOM line, PCBWay BOM + centroid files, `hardware/rev-a/ORDERING.md`
- [x] Firmware host checks: battery-logic unit tests, BLE PIN-pairing test, pin map vs. schematic (`firmware/README.md`)
- [x] Compile for the Apollo3: bring-up sketch (155 KB) and MeshCore board class (against MeshCore main); see `firmware/README.md`
- [ ] Manufacture 5 prototypes
- [x] Port MeshCore, first pass: companion (serial + BLE) and repeater build for the Apollo3 (`firmware/meshcore-port/`)
- [x] Enforce the BLE PIN: passkey-entry pairing added to ArduinoBLE (host-tested)
- [x] Idle sleep: the MCU sleeps (WFI) between radio, serial and BLE events (deep sleep needs a tickless core)
- [ ] Run the MeshCore port on a RAK11721 breakout and pair a phone (see `firmware/meshcore-port/README.md`)
- [ ] Benchmark against nRF52840 hardware (T-Deck Plus / WisMesh Tag)

## Start here

1. Buy a **RAK11721** breakout and run `firmware/bringup/lora_ping` against a second node.
2. Run `python3 tools/power_budget.py` to see the runtime tables.
3. Read `docs/open-issues.md` before touching the schematic.
4. To order boards: review the routing in KiCad (RF first, see `hardware/rev-a/floorplan.md`), then follow
   `hardware/rev-a/ORDERING.md`: Gerbers, a BOM with part numbers on every line, a centroid file, and every
   PCB and assembly option to choose.

## License

MIT (see `LICENSE`) for everything in this repository: the board design, scripts, firmware and docs. The two
patch files apply to other projects and stay under those projects' licenses when applied:
- `firmware/meshcore-port/meshcore.patch` patches MeshCore (MIT).
- `firmware/meshcore-port/arduinoble-passkey.patch` patches ArduinoBLE (LGPL-2.1).
