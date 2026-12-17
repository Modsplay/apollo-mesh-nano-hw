"""Purchasing data for every fitted BOM line: manufacturer part numbers for the active parts, connectors and
mechanicals, and a full specification for the passives (any brand that meets it is fine).

Keyed by the schematic Value (design.py), plus the footprint size for resistors and capacitors.
gen/pcbway.py turns the schematic BOM into the assembler's BOM with this table, and fails on any line it
can't map. Pinouts for the SOT-363/SOT-23 FETs were checked against the manufacturers' datasheets
(standard order: 1 S1, 2 G1, 3 D2, 4 S2, 5 G2, 6 D1; SOT-23: 1 G, 2 S, 3 D).
"""

# Value -> (manufacturer, MPN, description, sourcing note)
PARTS = {
    "RAK11720-9-SM-NI": ("RAKwireless", "RAK11720-9-SM-NI",
                         "RAK11720 module, Apollo3 Blue + SX1262, 900 MHz (US915), NO IPEX (RF on pads)",
                         "CONSIGNED or buy from RAKwireless store (PID 306048). Must be the -NI (no IPEX) variant."),
    "BQ25185DLH": ("Texas Instruments", "BQ25185DLHR", "1 A linear Li-ion charger with power path, WSON-10 2x2", ""),
    "TPS63900DSK": ("Texas Instruments", "TPS63900DSKR", "Buck-boost converter 75 nA Iq, WSON-10 2.5x2.5", ""),
    "SKY13351-378LF": ("Skyworks", "SKY13351-378LF", "SPDT RF switch 0.02-3 GHz, MLPD-6 1x1 mm", ""),
    "TPS22916CYFP": ("Texas Instruments", "TPS22916CYFPR", "Load switch 5.5 V 2 A with output discharge, DSBGA-4 (YFP)",
                     "C version (with QOD), not CN"),
    "LM66100DCK": ("Texas Instruments", "LM66100DCKR", "Ideal diode 5.5 V 1.5 A, SC-70-6", ""),
    "SN74LVC1G04DCK": ("Texas Instruments", "SN74LVC1G04DCKR", "Single inverter, SC-70-5 (DCK)", ""),
    "NTJD4152P": ("onsemi", "NTJD4152PT1G", "Dual P-MOSFET -20 V 0.88 A, SC-88/SOT-363", ""),
    "NTJD4001N": ("onsemi", "NTJD4001NT1G", "Dual N-MOSFET 30 V 250 mA, VGS(th) 1.5 V max, SC-88/SOT-363", ""),
    "DMG2305UX": ("Diodes Inc.", "DMG2305UX-7", "P-MOSFET -20 V, VGS(th) -0.9 V max, SOT-23", ""),
    "2N7002": ("Nexperia", "2N7002,215", "N-MOSFET 60 V 300 mA, SOT-23", "Any 2N7002 in SOT-23 (G-S-D pinout) is fine"),
    "ESD5Z5.0T1G": ("onsemi", "ESD5Z5.0T1G", "TVS 5 V unidirectional, SOD-523", "Cathode (band) to pad 1 = VBUS"),
    "ESD601DPY": ("Texas Instruments", "ESD601DPYR", "ESD diode bidirectional 0.3 pF, 0402 (X1SON-2)", "RF line: do not substitute a higher-capacitance part"),
    "LTST-C191KGKT": ("Lite-On", "LTST-C191KGKT", "LED green 0603", "Cathode to pad 1"),
    "USB4105-GF-A": ("GCT", "USB4105-GF-A", "USB-C receptacle, 16-pin USB 2.0, SMT with through-hole shell pegs", ""),
    "JST-PH 3P": ("JST", "S3B-PH-SM4-TB(LF)(SN)", "PH 2.0 mm 3-pin SMT right-angle header", ""),
    "JST-SH 6P": ("JST", "SM06B-SRSS-TB(LF)(SN)", "SH 1.0 mm 6-pin SMT right-angle header", ""),
    "U.FL": ("Hirose", "U.FL-R-SMT-1(10)", "U.FL coaxial receptacle, SMT", ""),
    "CHS-06B": ("Nidec Components", "CHS-06TB", "DIP switch 6-position, 1.27 mm pitch, SMT gull-wing, tape", "CHS-06B (tube) also fits"),
    "USER B3U-3000P": ("Omron", "B3U-3000P", "Tactile switch, side-actuated, SMT 3x2.5 mm", ""),
    "RESET B3U-1000P": ("Omron", "B3U-1000P", "Tactile switch, top-actuated, SMT 3x2.5 mm", ""),
    "2.2u DFE252012F-2R2M": ("Murata", "DFE252012F-2R2M=P2", "Inductor 2.2 uH 1008 (2520), metal alloy", ""),
    "Johanson 2450AT18A100": ("Johanson Technology", "2450AT18A100E", "2.45 GHz chip antenna 1206", ""),
}

# Footprint lines that are board copper only: nothing to buy or place.
NOT_PLACED = {"UART pads"}   # J5 test pads

_PKG = {"0402": "0402 (1005 metric)", "0603": "0603 (1608 metric)", "0805": "0805 (2012 metric)", "1206": "1206 (3216 metric)"}

# Capacitors: (value, size) -> (voltage, dielectric, note)
CAPS = {
    ("4.7u", "0805"): ("25 V", "X5R", "USB VBUS input"),
    ("10u", "0805"): ("16 V", "X5R", ""),
    ("10u", "0603"): ("10 V", "X5R", ""),
    ("22u", "0603"): ("6.3 V", "X5R", ""),
    ("1u", "0603"): ("16 V", "X5R", ""),
    ("1n", "0603"): ("50 V", "X7R", ""),
    ("100n", "0603"): ("16 V", "X7R", ""),
    ("100n", "0402"): ("16 V", "X7R", ""),
    ("33p", "0402"): ("50 V", "C0G/NP0", ""),
    ("100p", "0402"): ("50 V", "C0G/NP0", "RF DC block: C0G only (e.g. Murata GRM1555C1H101JA01D)"),
    ("100u low-leak", "1206"): ("6.3 V", "X5R", "Ceramic MLCC (not tantalum/electrolytic): low leakage"),
}


def size_of(footprint):
    for s in _PKG:
        if f"_{s}_" in footprint:
            return s
    return None


def lookup(value, footprint):
    """-> dict(manufacturer, mpn, description, note) or None if unmapped. Passives get a spec, no MPN."""
    if value in PARTS:
        m, p, d, n = PARTS[value]
        return {"manufacturer": m, "mpn": p, "description": d, "note": n}
    size = size_of(footprint)
    if footprint.startswith("Resistor_SMD:") and size:
        v = value.replace(" 1%", "")
        tol = "1%"
        if v == "0":
            return {"manufacturer": "Any", "mpn": "", "description": f"Resistor 0 ohm jumper, {_PKG[size]}, thick film",
                    "note": "RF path (0402): keep 0 ohm until the antenna is tuned" if size == "0402" else ""}
        power = "1/16 W" if size == "0402" else "1/10 W"
        return {"manufacturer": "Any", "mpn": "",
                "description": f"Resistor {v}ohm {tol} {power}, {_PKG[size]}, thick film", "note": ""}
    if footprint.startswith("Capacitor_SMD:") and size and (value, size) in CAPS:
        volt, diel, note = CAPS[(value, size)]
        v = value.replace(" low-leak", "")
        return {"manufacturer": "Any", "mpn": "",
                "description": f"Capacitor MLCC {v}F {volt} {diel} +/-10% or better, {_PKG[size]}", "note": note}
    return None
