# Rev A schematic spec (concept, superseded)

> **Superseded by the generated KiCad project in `kicad/`** (see `kicad/README.md` and `kicad/netlist.md`).
> Kept for design history. Where this file and the schematic differ, the schematic wins. Notable
> differences: charging is disabled through BQ25185 CE (not the TS pin), DIP6 selects LiFePO₄, LM66100 CE
> goes to VOUT, and the Q6 reverse-polarity FET was removed.

One section per hierarchical sheet. Net names here are the net names in KiCad.
Reference designators match `bom.csv`.

## Global nets

| Net | Description |
|---|---|
| `VBUS` | USB-C 5 V, after the TVS |
| `VBAT_IN` | Battery connector +, after JP1 |
| `CHG_BAT` | BQ25185 BAT pin (the charger side of Q1) |
| `CHG_SYS` | BQ25185 SYS output |
| `VSYS` | Diode-OR of `CHG_SYS` and `VBAT_IN`, the TPS63900 input |
| `3V3` | TPS63900 output, after JP2 |
| `3V3_EXP` | Expansion-port supply, after the TPS22916 load switch |
| `MODE_CHG` | SW3 output: high = charging allowed |
| `RF_LORA` | RAK11720 LoRa RF pad, 50 Ω |
| `RF_LORA_INT` / `RF_LORA_EXT` | RF switch outputs to the PCB antenna / U.FL |
| `RF_BLE` | RAK11720 BLE RF pad, 50 Ω, to the BLE antenna via its π network |

## Sheet 1: USB-C and charger

- **J2 USB-C** (16-pin, power + USB2 footprint; D+/D− are no-connect because Apollo3 has no native USB).
  - CC1 and CC2 each get **5.1 kΩ to GND** (sink advertisement). Without these, C-to-C cables supply no power.
  - VBUS → **D1** TVS (5 V working) → `VBUS`.
- **U2 BQ25185**: VIN = `VBUS`, SYS = `CHG_SYS`, BAT = `CHG_BAT`.
  - VSET: `R_VSET_A` + SW2-switched `R_VSET_B` (see power-architecture.md).
  - ISET: `R_ISET_LO` + SW4-switched `R_ISET_HI`.
  - TS: 10 kΩ fixed (or the NTC on optional J1 pin 3) to GND **through Q2b**.
  - Status: 1 MΩ pull-up to `3V3` → `CHG_STAT` GPIO.
  - Caps per datasheet on VIN, SYS and BAT (**VERIFY** values).
- `VBUS` → 1 MΩ / 2 MΩ divider → `VBUS_DET` GPIO.

## Sheet 2: Battery input and mode logic

- **J1** JST-PH 2-pin (S2B-PH-SM4-TB or similar). An optional 3rd pad for the NTC is DNP by default.
- **Q6** reverse-polarity P-FET (recommended, see open issues).
- **JP1** solder bridge (normally closed) → `VBAT_IN`.
- **Q1** dual P-FET, back-to-back (common source), between `VBAT_IN` and `CHG_BAT`. Gates tied, with 10 MΩ gate-to-source.
- **Q2** dual N-FET. Gates = `MODE_CHG`, 10 MΩ to GND, 1 nF to GND (noise immunity).
  - Q2a drain → Q1 gates.
  - Q2b drain → bottom of the TS resistor.
- **SW3** (DIP pole 3): `VBAT_IN` ↔ `MODE_CHG`.
- **U6 LM66100 (ID1)**: IN = `VBAT_IN`, OUT = `VSYS`, CE tied to enable.
- **U7 LM66100 (ID2)**: IN = `CHG_SYS`, OUT = `VSYS`, CE tied to enable.
- Battery sense: Q4 P-FET (high side) + Q5 N-FET (gate = `BAT_SENSE_EN`) → 1 MΩ / 499 kΩ → `VBAT_ADC`, with 100 nF to GND.

## Sheet 3: Regulator

- **U3 TPS63900**: VIN = `VSYS`, VOUT → JP2 → `3V3`.
  - Inductor and VSEL/output-set resistors per datasheet (**VERIFY**).
  - 3V3: 100 µF low-leakage polymer or MLCC bank, plus 10 µF + 100 nF at U1 VDD.

## Sheet 4: RAK11720 and RF

- **U1 RAK11720 (RF-pad variant)**. Pin usage: see `pinout.md`.
- **LoRa path:** `RF_LORA` → **U4 SKY13351-378LF** SPDT (candidate) → RF1 `RF_LORA_INT` → π network (3 × 0402, DNP-capable) → **ANT1** 915 MHz chip or PCB antenna. RF2 `RF_LORA_EXT` → **J3** U.FL with a low-capacitance ESD diode.
  - DC-blocking caps on every RF port where U4 needs them (**VERIFY**: the SKY13351 needs DC blocks if any DC is present on RF lines).
  - V1 = `ANT_SEL`, V2 = `ANT_SEL_N` (from U8 74LVC1G04 inverter, supplied from 3V3).
  - `ANT_SEL`: 1 MΩ pull-down, and SW1 connects it to 3V3. OFF = internal (the default).
- **BLE path:** `RF_BLE` → π network → **ANT2** 2.4 GHz chip/PCB antenna. Keep ANT1 and ANT2 at opposite ends of the board.
- 50 Ω grounded-coplanar waveguide on L1 over L2 ground. Via-fence the RF traces.

## Sheet 5: User I/O, debug, expansion

- **SW_USER** momentary tact switch → GP45 (Apollo3 internal pull-up, or 1 MΩ external).
- **SW_RST** → module RST.
- **D2** status LED (low-current red/green) + 4.7 kΩ → GP4. There is no DIP for the LED in Rev A, so firmware controls it.
- **J4 SWD** pads: 3V3, SWDIO (GP21), SWCLK (GP20), SWO, RST, GND. Use a Tag-Connect TC2030-NL footprint if it fits, else 1.27 mm pads.
- **J5 UART** pads: TX (GP39), RX (GP40), GND.
- **J6 expansion**, JST-SH 6-pin: `3V3_EXP`, GND, EXP_UART_TX, EXP_UART_RX, SDA (GP25), SCL (GP27).
  - **U5 TPS22916** load switch: IN = 3V3, OUT = `3V3_EXP`, ON = `EXP_PWR_EN` GPIO **AND** SW5. SW5 sits in series between the GPIO and the ON pin, with a 1 MΩ pull-down on ON. With SW5 OFF the port can't be powered, whatever the firmware does.
  - Backfeed protection: firmware sets the expansion UART/I²C pins to high-Z/analog whenever `3V3_EXP` is off. I²C pull-ups (4.7 kΩ) go to `3V3_EXP`, **not** `3V3`, so an unpowered accessory isn't fed through them.
- **SW1–SW6**: 6-position 1.27 mm SMD DIP (CHS-06TA or similar).

## ERC checklist

- No net is both an output of the charger and connected directly to `VBAT_IN`. Every path goes through Q1 or ID1.
- `MODE_CHG` has exactly one pull-down and one switch.
- Every DIP pole has a defined OFF state (a pull resistor).
- Every external connector pin has ESD protection or a documented reason it doesn't.
