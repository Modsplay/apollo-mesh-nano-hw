# Antenna selection and validation plan

The 915 MHz antenna sets the board size and the device's range. A free-space quarter wave is
about 82 mm, and this board is 35 mm long. Whatever antenna goes on it will be electrically small,
so efficiency has to be measured, not assumed.

**Principle from the design chat:** don't give up LoRa range to save 5 mm.

## Step 1: shortlist (before layout)

For each candidate 915 MHz chip antenna, collect: the vendor's minimum ground-plane length and
width, the clearance drawing, the reference matching network, and the efficiency measured on the
vendor's eval board *at a ground-plane size close to ours*. Reject parts whose datasheet
efficiency is quoted only on an 80+ mm ground plane.

Shortlist 2–3 chip antennas plus one meandered PCB-trace design as the fallback.
For BLE, a 2.4 GHz chip antenna or an inverted-F trace is straightforward at this size.

## Step 2: antenna test coupon (cheap and fast; do this first)

Fab a 30 × 45 mm (Rev A board size), 4-layer, 0.8 mm coupon with the same stackup and keepouts as Rev A. Lay out a
footprint for each shortlisted antenna, then a π network, a U.FL connector and solid ground. Leave
the active parts off. This decouples RF tuning from the rest of the bring-up.

## Step 3: tuning (VNA)

- Measure S11 at the U.FL with a NanoVNA-class or better VNA, after calibrating at the reference plane.
- Tune the π network for **S11 < −10 dB across 902–928 MHz**.
- Retune in each environment, because detuning is large at this size:
  1. Bare board
  2. Board + battery pouch fitted
  3. Inside the enclosure
  4. In hand / on a keyring with metal keys
- Final values are chosen for condition 3 (enclosure + battery).

## Step 4: radiated comparison (no chamber needed)

Relative tests against a known reference node (T-Deck Plus or WisMesh Tag):

| Test | Method | Pass target |
|---|---|---|
| Conducted TX power | SX1262 into an attenuator + SDR/power meter, at +22 dBm setting | Within 1 dB of setting at the U.FL |
| RF switch loss | Internal vs external path, same antenna | < 0.5 dB |
| Relative RSSI | Fixed far node, 100+ packets each from Apollo (internal), Apollo (external whip) and reference node, same spot and orientation | Internal antenna within 6 dB of the reference node |
| Orientation | Repeat at 4 orientations + in pocket | Document; no nulls > 15 dB |
| Range walk | MeshCore ping along a fixed route | Note the last successful hop distance |

Use `firmware/bringup/lora_ping`, which prints RSSI and SNR per packet.

## Step 5: decide

- If the best internal antenna is within 6 dB of the reference node **in the enclosure**, keep it.
- If not, try a larger ground plane (longer board) before considering anything else. Rev A is already 30 × 45 mm.
- The external U.FL path is the escape hatch for fixed and repeater use either way.

## Note on the RF switch

Confirm in the SKY13351-378LF datasheet that its compression point (P0.1dB) handles +22 dBm at
915 MHz with a 3.3 V control voltage, and check its harmonics. If it falls short, choose a
higher-power SPDT before layout.
