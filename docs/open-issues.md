# Open issues and unverified assumptions

✱ = blocks PCB layout. Updated after schematic draft 1 (`hardware/rev-a/kicad/`).

## Resolved by datasheet in draft 1
- TPS63900: 3.3 V = CFG1 36.5 kΩ + CFG2 0 Ω (SEL high). It delivers > 400 mA at VIN ≥ 2.0 V, so dead-AA +22 dBm TX is covered.
- BQ25185 pinout, ISET (300/R), VSET table (18 kΩ = 4.2 V, 3.6 kΩ = 3.6 V, open = charge disabled), and CE active-low.
- LM66100 pinout. CE must go to VOUT for reverse blocking (it does in the schematic). VIN tolerates −6 V, so **Q6 was dropped**.
- TPS22916 ball map and ON thresholds (VIH 1 V; 750 kΩ smart pull-down).
- SKY13351-378LF: MLPD 1×1 mm (not SC-70), pinout, truth table, P0.5dB +30 dBm, DC blocks needed on all RF ports.
- Full RAK11720 pin table and GPIO assignments (`hardware/rev-a/pinout.md`).

## Power
- ✱ **BQ25185 VSET bin edges**: confirm 18k‖3.6k = 3.0 kΩ (both DIP2 and DIP6 ON) reads as 3.6 V rather than an undefined bin. Also confirm that 10 MΩ reads as "> 180 kΩ / disabled".
- **CE pull-up to SYS**: confirm CE's absolute maximum ≥ 4.5 V and its logic thresholds.
- **SKY13351 ICC 5 µA** is now the biggest static drain (see power-architecture.md). Decide whether to gate its control supply in deep sleep.
- **Q1 / Q2 / Q4 / Q5 part selection**: Q1 needs low Rds(on) at |Vgs| ≈ 2.5 V; Q2 needs Vgs(th) max ≤ 1.2 V. Confirm the dual SOT-363 pinout (1 S1, 2 G1, 6 D1 / 4 S2, 5 G2, 3 D2) against the chosen part.
- Lithium over-discharge: U6 bypasses the charger's BUVLO, so only **protected packs** are allowed. Firmware also cuts off at 3.0 V (LiPo) / 2.5 V (LiFePO₄).

## RF
- ✱ Antennas chosen (AE1 TI SWRA416, AE2 Johanson 2450AT18A100). Still to do: ground-clearance rules at layout and π-match tuning (`antenna-validation.md`).
- RAK11720 footprint drawn. ✱ Does the module's LoRa RF pad carry DC? (The DC block is fitted regardless.)
- SX1262 TCXO voltage and DIO2 RF-switch use (find out on the RAK11721).

## Module / debug
- SWO (pin 21) is the Apollo3 **boot pin**. Confirm the strap level needed for normal boot vs SBL. A DNP 100 kΩ pull-down is provided.
- Tag-Connect TC2030 pin mapping vs your debug adapter (the schematic uses the common Cortex/ARM-10 → TC2030 mapping).
- Pins 1/2: RAK's page says UART1 in one place and UART2 in another.

## Footprints (all assigned; `kicad/gen/check_footprints.py` checks pads against symbol pins)
- Custom, drawn from manufacturer drawings (`kicad/apollo-mesh-nano.pretty`): RAK11720 (RAK land
  pattern 0.7 × 1.8 mm, P1.0), SKY13351 MLPD-6 (Skyworks Fig. 12), TPS22916 YFP (TI land pattern),
  UART test pads. ✱ Before ordering, overlay these on the PDFs at 1:1 (or in KiCad) once.
- TPS63900 uses KiCad's generic `WSON-10-1EP_2.5x2.5mm_P0.5mm_EP1.2x2mm`. The EP width matches DSK0010A;
  confirm the EP length against TI's land pattern.
- L1 uses the generic 1008 land pattern. Compare it with Murata's recommended pattern for DFE252012F.
- ✱ AE1 = TI SWRA416 PCB helical antenna (free, but it takes ~25 × 13 mm at the LoRa end of the board, and
  the π-match must be tuned on real boards). With it, 25 × 35 mm didn't fit, so the board grew to 30 × 40 mm, then to 30 × 45 mm for routing room (`floorplan.md`). A 915 MHz chip antenna is the way back toward a smaller board.

## Layout (placed and routed; KiCad DRC clean)
- ✱ Get the fab's real 4-layer 0.8 mm stackup. Then replace the placeholder in the board file and compute the
  50 Ω GCPW width for the `RF` net class (currently 0.3 mm, a guess).
- ✱ Redraw the AE2 keepout from Johanson's 2450AT18A100 layout drawing (the current 4 × 7 mm is a placeholder).
- KiCad 10.0.9 checks are clean on the routed board: ERC 0; DRC 0 violations (warnings included), 0 unconnected,
  0 schematic parity.
- ✱ Review the autorouted RF chains before ordering, and add via fences and edge stitching vias. RF tracks are
  0.2 mm with a 0.2 mm gap (50 Ω GCPW on the placeholder stackup); the order asks the fab to adjust the width
  under impedance control (`hardware/rev-a/ORDERING.md`). The SKY13351's input stub is necked to 0.12 mm for 1.2 mm at its 0.35 mm-pitch pins; at
  915 MHz that's electrically tiny, but check it on the VNA.
- Order the board with **1 oz inner copper**: In2 carries some power tracks (sized for it), on top of the 3V3 pour.
- The routing is a first pass made to pass DRC, not hand-optimised (about 270 vias). Tidy it in KiCad if you like:
  KiCad's DRC is the check that matters.
- Battery pouch position vs. both antenna keepouts. Expose DIP1 through the battery door.

## Firmware / ecosystem
- MeshCore port (`firmware/meshcore-port/`): builds, untested on hardware. BLE PIN pairing is added and host-tested but
  hasn't paired with a real phone. ✱ The BLE MTU must reach 179 bytes on the Apollo3 controller.
- Sleep is WFI (light) sleep only: the SparkFun core's mbed-os has no tickless RTOS, so deep sleep would stall
  the RTOS tick. Measure the real saving on hardware; a tickless core build is the route to µA idle current.
- RadioLib: the sketch and MeshCore are on 7.x; 8.0 changed the API. The Artemis Module variant has no global
  `SPI`, so RadioLib needs `radiolib_apollo3.h` force-included (done in `lora_ping/build.sh`). A PlatformIO
  build will need the same flag.
- Nothing has run on real hardware yet. The sketch compiles; the SX1262 pin map, TCXO voltage (1.8 V) and
  DIO2-as-RF-switch setting still need confirming on a RAK11721 breakout.
- Ambiq and RAK11720 long-term availability and price (the cost advantage is still a hypothesis).
