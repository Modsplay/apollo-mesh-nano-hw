#!/usr/bin/env python3
"""Check the firmware pin map against the schematic: python3 tools/check_pinmap.py

Every board signal in firmware/bringup/lora_ping/board_pins.h must name the Apollo3 pad (GPn) that the
schematic (hardware/rev-a/kicad/gen/design.py) wires to that net on the RAK11720, and the PlatformIO
defines for MeshCore must agree with board_pins.h.
"""
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "hardware", "rev-a", "kicad", "gen"))
from design import SHEETS  # noqa: E402
from symbols import _RAK  # noqa: E402

# board_pins.h define -> schematic net on U1
SIGNALS = {
    "PIN_VBAT_ADC": "VBAT_ADC", "PIN_USER_BUTTON": "BTN_USER", "PIN_STATUS_LED": "LED",
    "PIN_I2C_SDA": "I2C_SDA", "PIN_I2C_SCL": "I2C_SCL", "PIN_DEBUG_TX": "DBG_TX", "PIN_DEBUG_RX": "DBG_RX",
    "PIN_BAT_SENSE_EN": "BAT_SENSE_EN", "PIN_EXP_PWR_EN": "EXP_PWR_EN", "PIN_CHG_STAT1": "CHG_STAT1",
    "PIN_CHG_STAT2": "CHG_STAT2", "PIN_VBUS_DET": "VBUS_DET", "PIN_EXP_UART_TX": "EXP_TX_MCU",
    "PIN_EXP_UART_RX": "EXP_RX_MCU",
}
# platformio.ini define -> board_pins.h define
PIO = {"P_LORA_NSS": "PIN_LORA_NSS", "P_LORA_SCLK": "PIN_LORA_SCK", "P_LORA_MISO": "PIN_LORA_MISO",
       "P_LORA_MOSI": "PIN_LORA_MOSI", "P_LORA_RESET": "PIN_LORA_RESET", "P_LORA_DIO_1": "PIN_LORA_DIO1",
       "P_LORA_BUSY": "PIN_LORA_BUSY", "PIN_STATUS_LED": "PIN_STATUS_LED", "PIN_USER_BTN": "PIN_USER_BUTTON"}
# The SX1262 sits inside the module; the schematic records its wiring as a note on the U1 block.
INTERNAL = {"PIN_LORA_NSS": 11, "PIN_LORA_SCK": 8, "PIN_LORA_MISO": 9, "PIN_LORA_MOSI": 10,
            "PIN_LORA_RESET": 17, "PIN_LORA_DIO1": 15, "PIN_LORA_BUSY": 16, "PIN_LORA_RFSW_PWR": 18}


def main():
    hdr = open(os.path.join(ROOT, "firmware", "bringup", "lora_ping", "board_pins.h")).read()
    defs = {m.group(1): int(m.group(2)) for m in re.finditer(r"#define\s+(PIN_\w+)\s+(-?\d+)\b", hdr)}
    ini = open(os.path.join(ROOT, "firmware", "meshcore-port", "variants", "apollo_mesh_nano", "platformio.ini")).read()
    pio = {m.group(1): int(m.group(2)) for m in re.finditer(r"-D\s+(\w+)=(-?\d+)\b", ini)}

    u1, note = None, ""
    for sh in SHEETS:
        for b in sh.blocks:
            for p in b.parts:
                if p.ref == "U1":
                    u1, note = p, b.note
    gp_of_net = {}
    for pin, net in u1.nets.items():
        m = re.match(r"GP(\d+)", _RAK[int(pin)])
        if m:
            gp_of_net[net] = int(m.group(1))

    fails = []
    for d, net in SIGNALS.items():
        if net not in gp_of_net:
            fails.append(f"{d}: net {net} is not on a U1 GPIO")
        elif defs.get(d) != gp_of_net[net]:
            fails.append(f"{d} = {defs.get(d)}, schematic puts {net} on GP{gp_of_net[net]}")
    for d, gp in INTERNAL.items():
        if defs.get(d) != gp:
            fails.append(f"{d} = {defs.get(d)}, module wiring is GP{gp}")
        if f"GP{gp}" not in note and d != "PIN_LORA_RFSW_PWR":
            fails.append(f"{d}: GP{gp} missing from the U1 block note")
    for k, d in PIO.items():
        if pio.get(k) != defs.get(d):
            fails.append(f"platformio.ini {k}={pio.get(k)} but board_pins.h {d}={defs.get(d)}")
    used = [g for g in defs.values() if g >= 0]
    if len(used) != len(set(used)):
        fails.append(f"a GPIO is assigned twice: {sorted(used)}")
    for f in fails:
        print("FAIL", f)
    print(f"{len(SIGNALS)} board signals, {len(INTERNAL)} radio pins, {len(PIO)} PlatformIO defines checked: "
          f"{'OK' if not fails else str(len(fails)) + ' failure(s)'}")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
