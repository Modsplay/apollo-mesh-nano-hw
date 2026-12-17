# DIP switch configuration (DIP1, 6-position, 1.27 mm SMD)

In the schematic, DIP1 unit *n* is position *n*. Every position is pure hardware: none of them
carries RF, and none carries main supply current. **All OFF is the factory default. In that
state the board is safe with any battery and never charges.**

| Pos | Function | OFF (default) | ON | Sheet |
|---|---|---|---|---|
| 1 | LoRa antenna | Internal PCB antenna | External U.FL | MCU RF |
| 2 | LiPo charge voltage | — | 4.20 V (18 kΩ on VSET) | Power In |
| 3 | Charge path | **Disconnected + CE disabled** | Connected (charging allowed) | Battery |
| 4 | Charge current | 100 mA | 250 mA | Power In |
| 5 | Expansion power | Hard off | Allowed (firmware enables it via GP37) | IO |
| 6 | LiFePO₄ charge voltage | — | 3.60 V (3.6 kΩ on VSET) | Power In |

With neither 2 nor 6 ON, VSET is open and the charger is disabled, but USB still powers the board.

## Battery setups

| Battery | 2 | 3 | 4 | 6 |
|---|---|---|---|---|
| 2×AA / 2×AAA (alkaline, NiMH, lithium primary) | OFF | **OFF** | — | OFF |
| LiPo pouch (protected) | **ON** | ON | ON if ≥ 250 mAh | OFF |
| LiFePO₄ pouch (protected) | OFF | ON | ON if ≥ 250 mAh | **ON** |

Change positions 2, 3 and 6 only with **USB and battery disconnected**, because the charger reads
VSET at power-up. Change position 1 only while the radio is idle.

## Silkscreen legend

```
1 ANT   INT|EXT
2 LIPO  -|4V2
3 CHG   OFF|ON   <- OFF for AA/AAA
4 ICHG  100|250
5 EXP   OFF|ON
6 LFP   -|3V6
POWER OFF BEFORE CHANGING 2/3/6
```
