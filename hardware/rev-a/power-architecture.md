# Rev A power architecture: universal battery input

Implemented in `kicad/` (sheets **Power In**, **Battery**, **Regulator**). Values were checked against
TI SLUSF65B (BQ25185), SLVSET3D (TPS63900) and SLVSEZ8A (LM66100). Draft 1 changed several
choices from the first concept; they are listed at the end.

Requirements:
1. **One** battery connector for LiPo (4.2 V), LiFePO₄ (3.6 V) or 2×AA/AAA alkaline.
2. Charge lithium cells from USB-C at the correct voltage.
3. **Never** send charge current to alkaline cells. Enforced in hardware.
4. Run from USB with or without a battery fitted.
5. Add < ~1–2 µA of static drain.

## Block diagram

```
USB-C ─VBUS─►[ BQ25185 ]─SYS(4.5 V)──►[ U7 LM66100 ]──┐
             │ IN    BAT ◄──┐                           ├─► VSYS ─►[ TPS63900 ]─JP2─► 3V3 (100 µF bulk)
             │ CE  VSET ISET│                           │   EN,SEL tied high: 3.3 V, >400 mA @ VIN ≥ 2.0 V
             │  ▲    │    │ │ CHG_BAT                   │
             │  │  DIP2 DIP4│                           │
             │  │  DIP6     └─[Q1 back-to-back PMOS]─┐  │
             │  └──────── Q2B ◄─ MODE_CHG ◄─ DIP3 ◄──┤  │
             │            Q2A ──► Q1 gates           │  │
J1 BAT+ ─JP1─────────────────────────────── VBAT_IN ─┴─►[ U6 LM66100 ]──┘
                                              └─[Q4/Q5 switched 1M/499k]─► VBAT_ADC (GP12)
```

## Three independent charge interlocks

With every DIP OFF (the factory default, and also the state if a switch contact fails open),
charging is impossible for three separate reasons:

| # | Mechanism | Default (OFF) | Enabled by |
|---|---|---|---|
| 1 | **Physical disconnect**: Q1 back-to-back PMOS between charger BAT and battery | Q1 off, body diodes oppose, so the paths are disconnected | DIP3 ON → MODE_CHG high → Q2A on → Q1 on |
| 2 | **Charger CE** (active-low): 1 MΩ pull-up to SYS | CE high = charging disabled | DIP3 ON → Q2B pulls CE low |
| 3 | **ILIM/VSET open**: 10 MΩ only, which is > 180 kΩ = "Charge Disabled" (Table 6-1) | No charge voltage selected | DIP2 (18 kΩ → 4.20 V) or DIP6 (3.6 kΩ → 3.60 V) |

With VSET open, the BQ25185 still regulates SYS and powers the board from USB. That's how
alkaline mode runs on USB.

Charging a LiPo takes DIP3 + DIP2. Charging LiFePO₄ takes DIP3 + DIP6. With DIP2 and DIP6 both
ON, VSET sees 18k‖3.6k = 3.0 kΩ, which falls between the 3.6 kΩ (3.6 V) and 2.4 kΩ (3.6 V)
rows. The mistake therefore lands on the **safe** voltage. (Bin boundaries aren't published, so
this is still a **VERIFY** item.)

The BQ25185 samples ILIM/VSET at power-up, so DIP2 and DIP6 must be changed with power removed (silkscreen).

Remaining single-point failure: a DIP3 pole welded *closed* together with alkaline cells fitted.
Mechanism 3 still blocks charging, because DIP2/DIP6 would also have to be ON.

## Discharge path: ideal-diode OR

- `U6`: VBAT_IN → VSYS. `U7`: CHG_SYS → VSYS.
- **Both LM66100s run in always-on reverse-current-blocking mode: CE tied to VOUT** (datasheet
  8.3.2). With CE tied to GND, the part does **not** block reverse current. U6's CE goes through
  1 kΩ, the RCE the datasheet recommends for reverse-polarity events.
- With USB present, SYS (4.5 V) is above any battery voltage, so U6 turns off and the battery rests.
- Without USB in lithium mode, both diodes conduct (BATFET path and direct path), which is harmless.
- Iq is about 150 nA each at 3.6 V.

## Reverse polarity

The LM66100's VIN withstands −6 V and stays off. Q1 blocks in both directions. A reversed pack
pulls MODE_CHG negative, which keeps Q2 off. The divider path leaks only µA, through 1.5 MΩ, into
the ADC pin's clamp. **The separate reverse-polarity P-FET (Q6) is no longer needed and has been removed.**

## Charge current (DIP4)

ICHG = K_ISET / R_ISET, with K ≈ 300 A·Ω. 3.0 kΩ gives 100 mA. DIP4 adds 2.0 kΩ in parallel
(1.2 kΩ total) for 250 mA. Only use 250 mA with packs ≥ 250 mAh.

## Regulator

TPS63900: EN and SEL tied to VSYS. SEL high selects VO(2), set by CFG1 = 36.5 kΩ and CFG2 = 0 Ω,
which gives 3.3 V with no input current limit. CFG3 = 0 Ω sets VO(1) = 1.8 V (unused). L = 2.2 µH
(DFE252012F-2R2M), CIN = 10 µF, COUT = 22 µF, plus 100 µF bulk after JP2. The datasheet gives
**> 400 mA output for VIN ≥ 2.0 V at 3.3 V**, which covers +22 dBm TX (about 118 mA) from
nearly-dead AA cells.

Future option: drive SEL from a GPIO, so the board drops to a lower VO(1) during deep sleep
(DVS, 100 mV steps).

## Battery sense

High-side P-FET Q4 (10 MΩ gate pull-up) driven by Q5 from GP36. Divider 1 MΩ / 499 kΩ
(ratio 0.333) with 100 nF to GP12/ADC9. Allow 170 ms to settle. The ADC never sees VBAT
directly.

## Status

- STAT1 → GP44 and STAT2 → GP38. Both open-drain, 10 kΩ pull-ups (the datasheet allows 1–20 kΩ),
  and they only draw current while asserted.
- VBUS_DET → GP13 through 1 MΩ / 1.5 MΩ, so 5 V reads as 3.0 V.

## Static leakage (no USB, sleep)

| Source | Estimate |
|---|---|
| TPS63900 Iq | 0.075 µA |
| U6 + U7 LM66100 | ~0.15 + ~0.12 µA |
| MODE_CHG pull-down + Q1 gate R (DIP3 ON, 4.2 V / 10 MΩ each) | 0.84 µA |
| VSET 10 MΩ (pin bias; VERIFY) | ≤ 0.1 µA |
| SKY13351 RF switch control (ICC typ) | **5 µA** ← largest item |
| ANT_SEL 1 MΩ pull-down (only when DIP1 = external) | 3.3 µA |
| **Total, internal antenna** | **~6.3 µA** |

The RF switch dominates. Ways to cut it: gate the switch's control supply in deep sleep, or fit a
0 Ω link in place of the switch on boards built for one antenna only.

## Changes from the concept design

- Charge disable moved from a TS-fault trick to the real **CE pin**, and VSET-open was added as a third interlock.
- DIP6 (was reserved) now selects LiFePO₄. DIP2 now means "LiPo 4.2 V".
- LM66100 CE goes to VOUT, not GND.
- Q6 reverse-polarity FET removed.
- TPS63900 configuration and current capability confirmed from the datasheet.
