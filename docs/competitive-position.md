# Where Apollo Mesh Nano fits

Benchmark: **smaller than the RAKwireless WisMesh Tag** (nRF52840 + SX1262), at a lower cost
than Nordic-based nodes. Published WisMesh dimensions vary by source; check them against a
physical unit.

| | WisMesh Tag | Apollo Mesh Nano (target) |
|---|---|---|
| Footprint | ~92 × 59 mm | 60 × 35 mm (1,000 mAh) / 48 × 32 mm (500 mAh) |
| Thickness | ~7.5 mm | 15 mm / 12 mm |
| MCU | nRF52840, 256 KB RAM | Apollo3 Blue, 384 KB RAM |
| Radio | SX1262 | SX1262 |
| GPS | Internal | Optional, via the expansion port |
| External LoRa antenna | No | Yes (U.FL, DIP-selected) |
| Charging | Proprietary magnetic | USB-C |
| Batteries | Built-in Li | LiPo, LiFePO₄ or 2×AA/AAA |
| Water resistance | IP66 | TBD |

Footprint: about 2,100 mm² vs about 5,428 mm², roughly 61% smaller. The trade-off is that
Apollo Nano is thicker.

## Honest expectations

- With continuous RX, the SX1262 dominates current, so Apollo3 alone buys only about 6% runtime over nRF52840 (`tools/power_budget.py`). The large gains come from **firmware** (sleeping between packets, RX duty cycling, mailbox mode), and those gains would also help Nordic boards.
- The Apollo3's real advantages are cost exposure (less demand from the hobby mesh market), RAM headroom and a board designed around wearable power from the start.
- The biggest risks are ecosystem risks: tooling, the BLE stack and part availability.

## Cost targets (excluding battery and enclosure; unverified)

| Version | Target |
|---|---|
| Rev A (RAK11720 module) | $25–30 |
| Rev B (optimised, module) | $18–22 |
| Bare-chip production | $12–18 |
