# Ordering Rev A: PCB plus turnkey assembly (PCBWay or similar)

Everything needed for a quote is generated from the design, so it stays in step with the board:

| Upload | File |
|---|---|
| Gerbers + drill | `fab/apollo-mesh-nano-gerbers.zip` |
| BOM | `fab/pcbway/apollo-mesh-nano-pcbway-bom.xlsx` (`.csv` too): 50 lines, 76 parts, MPN or full spec on every line |
| Pick-and-place | `fab/pcbway/apollo-mesh-nano-pcbway-cpl.xlsx` (`.csv` too): mm from the board's lower-left corner |
| 3D (optional) | `fab/apollo-mesh-nano.step` |

To regenerate the files after a design change, run `gen/fab.py` and then `gen/pcbway.py`. `pcbway.py` stops
if a BOM line has no part number or spec in `gen/parts.py`.

## PCB options

| Option | Value |
|---|---|
| Layers | 4 |
| Size | 30 × 45 mm, single board (let the fab panelize) |
| Thickness | 0.8 mm |
| Material | FR-4, TG150 or better |
| Copper | **1 oz outer and 1 oz inner.** The inner default is often 0.5 oz; In2 carries power tracks |
| Finish | ENIG (flat pads for the 0.4 mm DSBGA, the 1×1 mm RF switch and the module LGA) |
| Min track / space | 0.12 mm track, 0.15 mm clearance |
| Vias | 0.45 mm pad, 0.2 mm drill (0.125 mm annular ring); not filled; mask as in the Gerbers |
| Other holes | USB-C shell: plated slots 0.6 × 1.4 mm and 0.6 × 1.7 mm. NPTH 0.65 mm (USB pegs) and 0.99 mm (Tag-Connect) |
| Solder mask / silk | Any colour; silk on both sides |
| **Impedance control** | **Yes. 50 Ω ±10 % single-ended, grounded coplanar (GCPW) on L1, referenced to L2 (solid GND).** The RF tracks are 0.2 mm wide with a 0.2 mm gap to the L1 ground pour, which is 50 Ω on a 0.1 mm L1–L2 prepreg at εr 4.4 (`tools/gcpw.py`). Allow the fab to adjust the width for their stackup. |
| Stackup | L1 signal + RF / L2 GND plane / L3 power + signal / L4 signal + parts. Ask for their 4-layer 0.8 mm stackup with a thin (≈0.1 mm) L1–L2 prepreg. |

## Assembly options

| Option | Value |
|---|---|
| Service | Turnkey (fab sources parts), quantity 5 |
| Sides | **Both**: 34 parts top, 42 bottom. All SMD. The USB-C shell tabs are paste-in-hole on top |
| Board-level fiducials | None. Ask the fab to add panel rails with fiducials |
| Consigned part | **U1 RAKwireless RAK11720-9-SM-NI** (900 MHz, **no IPEX**). Buy it from the RAKwireless store (PID 306048) and ship it to the fab, or ask them to source exactly that variant. The IPEX variant (-SM-I) will not work: its RF pads aren't connected. |
| Passives | "Any brand that meets the spec" for every R and C line. RF capacitors (100 pF) must be C0G |
| Do not place | C18, C19, C21, C22 (antenna matching, tuned later) and R29 (boot-pin strap). They are not in the BOM. J5 is test pads only. JP1/JP2 are bridged in copper and JP3 is open: no parts |

**Notes for the assembler's engineers** (paste these into the order):
- Pick-and-place X/Y are in mm from the board's lower-left corner. Bottom-side parts are given as seen from
  the top, with KiCad rotations. Please check the orientation of D1 (TVS: cathode to VBUS), D2 (LED),
  U5 (DSBGA-4: ball A1 marked), U4 (SKY13351 pin 1) and the SOT-363 parts Q1, Q2, U6 and U7.
- U1 is a 15.5 × 15 mm LGA module. Please inspect its centre pads (X-ray if available).
- 0 Ω R25/R26 sit in the antenna feeds. Keep them 0 Ω.

## After the boards arrive

1. Before powering up, check 3V3 and VSYS for shorts to GND. All DIP switches should be OFF, which is the safe default.
2. Power from USB-C. 3V3 should read 3.30 V. Then flash `firmware/bringup/lora_ping` over SWD (J4, TC2030-NL).
3. Tune the antenna matching parts (C18/C19 LoRa, C21/C22 BLE) on a VNA, with the board in its enclosure.
   See `antenna-validation.md`.

## Not covered by the order

- Battery, external U.FL antenna and enclosure.
- The open questions in `docs/open-issues.md`, in particular the SWO boot-pin strap (R29, not fitted) and the
  SKY13351 control-supply leakage.
