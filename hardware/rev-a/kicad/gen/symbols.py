"""Schematic symbol definitions for the Apollo Mesh Nano Rev A generator.

Coordinates are KiCad library coordinates (mm, Y up). Every pin endpoint is on the 1.27 mm grid.
Pin numbers come from the manufacturer datasheets noted in each definition.
"""
from __future__ import annotations

from dataclasses import dataclass, field

G = 2.54


@dataclass
class Pin:
    num: str
    name: str
    x: float
    y: float
    ang: int          # direction from the endpoint into the body (0 = +x, 90 = +y, 180 = -x, 270 = -y)
    length: float = G
    hidden: bool = False


@dataclass
class Sym:
    name: str
    ref: str                      # reference prefix
    units: dict[int, list[Pin]]   # unit -> pins
    gfx: list[tuple]              # ("rect", x1,y1,x2,y2) | ("poly", [(x,y),...], filled) | ("circle", cx,cy,r)
    show_pin_names: bool = False
    show_pin_numbers: bool = False
    body: tuple = (0, 0, 0, 0)    # body bbox x1,y1,x2,y2 (Y up), used for text placement
    kind: str = "two"             # "two" (vertical 2-pin), "ic", "fet", "h2" (horizontal 2-pin)
    text: list[tuple] = field(default_factory=list)  # ("text", x, y, str)


LIB: dict[str, Sym] = {}


def _add(s: Sym) -> Sym:
    LIB[s.name] = s
    return s


# ---------------------------------------------------------------- 2-pin vertical passives
def _vert2(name, ref, gfx, body, plen=1.27, pins=("1", "2"), names=("~", "~")):
    return _add(Sym(name, ref, {1: [Pin(pins[0], names[0], 0, 3.81, 270, plen),
                                    Pin(pins[1], names[1], 0, -3.81, 90, plen)]},
                    gfx, body=body, kind="two"))


_vert2("R", "R", [("rect", -1.016, 2.54, 1.016, -2.54)], (-1.016, -2.54, 1.016, 2.54))
_vert2("C", "C", [("poly", [(-2.032, 0.762), (2.032, 0.762)], False),
                  ("poly", [(-2.032, -0.762), (2.032, -0.762)], False)],
       (-2.032, -0.762, 2.032, 0.762), plen=3.048)
_vert2("L", "L", [("poly", [(0, 2.54), (0.9, 1.9), (0.9, 0.64), (0, 0), (0.9, -0.64),
                            (0.9, -1.9), (0, -2.54)], False)], (-0.5, -2.54, 1.0, 2.54))
# Diode: pin 1 = K (top), pin 2 = A (bottom). Anode at bottom, conducts upward.
_vert2("D", "D", [("poly", [(-1.27, -1.016), (1.27, -1.016), (0, 1.016), (-1.27, -1.016)], False),
                  ("poly", [(-1.27, 1.016), (1.27, 1.016)], False)],
       (-1.27, -1.016, 1.27, 1.016), plen=2.794, names=("K", "A"))
_vert2("D_TVS", "D", [("poly", [(-1.27, -1.016), (1.27, -1.016), (0, 1.016), (-1.27, -1.016)], False),
                      ("poly", [(-1.6, 1.4), (-1.27, 1.016), (1.27, 1.016), (1.6, 0.6)], False)],
       (-1.6, -1.016, 1.6, 1.4), plen=2.794, names=("K", "A"))
_vert2("LED", "D", [("poly", [(-1.27, 1.016), (1.27, 1.016), (0, -1.016), (-1.27, 1.016)], False),
                    ("poly", [(-1.27, -1.016), (1.27, -1.016)], False),
                    ("poly", [(1.6, 0.4), (2.6, 1.4)], False), ("poly", [(1.6, -0.6), (2.6, 0.4)], False)],
       (-1.27, -1.016, 2.6, 1.4), plen=2.794, pins=("2", "1"), names=("A", "K"))
# NOTE LED: pin 2 = A on top, pin 1 = K at bottom (KiCad LED_SMD footprints: 1 = K, 2 = A).


# ---------------------------------------------------------------- 2-pin horizontal (switch, jumper)
def _horiz2(name, ref, gfx, body, pins=("1", "2"), units=None):
    if units is None:
        units = {1: [Pin(pins[0], "~", -5.08, 0, 0, 2.54), Pin(pins[1], "~", 5.08, 0, 180, 2.54)]}
    return _add(Sym(name, ref, units, gfx, body=body, kind="h2"))


_SW_GFX = [("circle", -2.032, 0, 0.508), ("circle", 2.032, 0, 0.508),
           ("poly", [(-1.6, 0.3), (1.9, 1.6)], False)]
_horiz2("SW_Push", "SW", _SW_GFX + [("poly", [(0, 1.0), (0, 2.2)], False), ("poly", [(-1.2, 2.2), (1.2, 2.2)], False)],
        (-2.54, -0.6, 2.54, 2.2))
# 6-position DIP: unit n uses pins n and 13-n (standard SPSTx06 numbering).
_horiz2("SW_DIP_x06", "DIP", _SW_GFX + [("rect", -3.3, -1.3, 3.3, 2.3)], (-3.3, -1.3, 3.3, 2.3),
        units={n: [Pin(str(n), "~", -5.08, 0, 0, 1.78), Pin(str(13 - n), "~", 5.08, 0, 180, 1.78)]
               for n in range(1, 7)})
_horiz2("SolderJumper_Bridged", "JP", [("rect", -1.524, 1.016, -0.254, -1.016), ("rect", 0.254, 1.016, 1.524, -1.016),
                                       ("rect", -0.254, 0.381, 0.254, -0.381)], (-1.524, -1.016, 1.524, 1.016))
_horiz2("SolderJumper_Open", "JP", [("rect", -1.524, 1.016, -0.254, -1.016), ("rect", 0.254, 1.016, 1.524, -1.016)],
        (-1.524, -1.016, 1.524, 1.016))


# ---------------------------------------------------------------- MOSFETs
def _fet(name, ptype: bool, pinmap: dict[int, dict[str, str]]):
    # Gate left; N-channel: drain top / source bottom. P-channel: source top / drain bottom.
    top, bot = ("S", "D") if ptype else ("D", "S")
    units = {}
    for u, m in pinmap.items():
        units[u] = [Pin(m["G"], "G", -5.08, 0, 0, 3.81),
                    Pin(m[top], top, 2.54, 5.08, 270, 2.54),
                    Pin(m[bot], bot, 2.54, -5.08, 90, 2.54)]
    arrow = ([(-0.4, 0), (0.6, 0.5), (0.6, -0.5), (-0.4, 0)] if not ptype
             else [(0.6, 0), (-0.4, 0.5), (-0.4, -0.5), (0.6, 0)])
    gfx = [("poly", [(-1.27, -1.9), (-1.27, 1.9)], False),
           ("poly", [(-0.508, -2.3), (-0.508, 2.3)], False),
           ("poly", [(-0.508, 1.778), (2.54, 1.778), (2.54, 2.54)], False),
           ("poly", [(-0.508, -1.778), (2.54, -1.778), (2.54, -2.54)], False),
           ("poly", [(0.6, 0), (2.54, 0), (2.54, -1.778 if not ptype else 1.778)], False),
           ("poly", arrow, True),
           ("circle", 0.8, 0, 3.0)]
    return _add(Sym(name, "Q", units, gfx, body=(-2.2, -3.0, 3.8, 3.0), kind="fet"))


_SOT23 = {1: {"G": "1", "S": "2", "D": "3"}}
# Common dual SOT-363 pinout: 1 S1, 2 G1, 6 D1 / 4 S2, 5 G2, 3 D2  (VERIFY against chosen part)
_SOT363 = {1: {"S": "1", "G": "2", "D": "6"}, 2: {"S": "4", "G": "5", "D": "3"}}
_fet("NMOS", False, _SOT23)
_fet("PMOS", True, _SOT23)
_fet("NMOS_Dual", False, _SOT363)
_fet("PMOS_Dual", True, _SOT363)


# ---------------------------------------------------------------- generic boxes (ICs, connectors)
def ic(name, ref, left=(), right=(), bottom=(), min_w=10.16, show_numbers=True, hidden_stack=True,
       body_label=None):
    """left/right: list of (numbers, name) top-to-bottom; numbers may be a list for stacked pins.
    None entries leave a gap. bottom: list of (numbers, name) left-to-right."""
    rows = max(len(left), len(right), 1)
    name_w = lambda side: max([len(e[1]) for e in side if e] + [0]) * 1.0
    w = max(min_w, name_w(left) + name_w(right) + 5.08)
    w = round((w / G) + 0.4999) * G
    if bottom:
        w = max(w, (len(bottom) + 1) * G)
        w = round(w / (2 * G) + 0.4999) * 2 * G
    h = (rows + 1) * G
    x1, x2 = -w / 2, w / 2
    y1 = h / 2
    y1 = round(y1 / G + 0.4999) * G
    pins = []

    def put(nums, pname, x, y, ang):
        nums = nums if isinstance(nums, (list, tuple)) else [nums]
        for i, n in enumerate(nums):
            pins.append(Pin(str(n), pname, x, y, ang, G, hidden=(i > 0 and hidden_stack)))

    for i, e in enumerate(left):
        if e:
            put(e[0], e[1], x1 - G, y1 - G * (i + 1), 0)
    for i, e in enumerate(right):
        if e:
            put(e[0], e[1], x2 + G, y1 - G * (i + 1), 180)
    y2 = y1 - h
    if bottom:
        n = len(bottom)
        start = -(n - 1) * G / 2
        start = round(start / G) * G
        for i, e in enumerate(bottom):
            if e:
                put(e[0], e[1], start + i * G, y2 - G, 90)
    gfx = [("rect", x1, y1, x2, y2)]
    return _add(Sym(name, ref, {1: pins}, gfx, show_pin_names=True, show_pin_numbers=show_numbers,
                    body=(x1, y2, x2, y1), kind="ic"))


# TI BQ25185, DLH WSON-10 (SLUSF65B Table 4-1). Thermal pad numbered 11 (VERIFY footprint).
ic("BQ25185", "U",
   left=[("10", "IN"), ("4", "~{CE}"), ("6", "TS/MR"), ("7", "ILIM/VSET"), ("8", "ISET")],
   right=[("1", "SYS"), ("2", "BAT"), ("9", "~{STAT1}"), ("3", "~{STAT2}"), None],
   bottom=[("5", "GND"), ("11", "EP")])
# TI TPS63900, DSK WSON-10 (SLVSET3D Table 5-1). Thermal pad numbered 11.
ic("TPS63900", "U",
   left=[("10", "VIN"), ("1", "EN"), ("2", "SEL"), ("3", "CFG1"), ("4", "CFG2"), ("5", "CFG3")],
   right=[("6", "VOUT"), None, ("9", "LX1"), ("7", "LX2"), None, None],
   bottom=[("8", "GND"), ("11", "EP")])
# TI LM66100, DCK SC-70-6 (SLVSEZ8A pin table). CE active-low; ST open-drain.
ic("LM66100", "U",
   left=[("1", "VIN"), ("3", "~{CE}"), ("4", "NC")],
   right=[("6", "VOUT"), ("5", "~{ST}"), None],
   bottom=[("2", "GND")])
# TI TPS22916, YFP WCSP-4 (SLVSDO5 Table 5-1): A1 VOUT, A2 VIN, B1 GND, B2 ON.
ic("TPS22916", "U", left=[("A2", "VIN"), ("B2", "ON")], right=[("A1", "VOUT"), None], bottom=[("B1", "GND")])
# Skyworks SKY13351-378LF, MLPD-6 1x1 mm (datasheet 201132I Table 1).
# Truth table: VCTL1=0,VCTL2=1 -> INPUT-OUTPUT1 ; VCTL1=1,VCTL2=0 -> INPUT-OUTPUT2.
ic("SKY13351-378LF", "U",
   left=[("5", "INPUT"), None, ("6", "VCTL1"), ("4", "VCTL2")],
   right=[("1", "OUTPUT1"), ("3", "OUTPUT2"), None, None],
   bottom=[("2", "GND")])
# 74LVC1G04, SC-70-5 (DCK): 1 NC, 2 A, 3 GND, 4 Y, 5 VCC.
ic("74LVC1G04", "U", left=[("5", "VCC"), ("2", "A"), ("1", "NC")], right=[None, ("4", "Y"), None],
   bottom=[("3", "GND")])

# RAKwireless RAK11720, no-IPEX (RF pad) variant. Pin table from docs.rakwireless.com datasheet.
_RAK = {1: "GP43/UART1_RX", 2: "GP42/UART1_TX", 3: "GP12/ADC9", 4: "GP39/UART0_TX", 5: "GP40/UART0_RX",
        6: "GP45", 7: "GP21/SWDIO", 8: "GP20/SWDCK", 9: "GP27/I2C2_SCL", 10: "GP25/I2C2_SDA", 11: "GND",
        12: "LORA_RF", 13: "GP7/SPI0_MOSI", 14: "GP6/SPI0_MISO", 15: "GP5/SPI0_CLK", 16: "GP1/SPI0_NSS",
        17: "GND", 18: "GND", 19: "GP4", 20: "GP36", 21: "SWO/BOOT", 22: "~{RST}", 23: "GND", 24: "VDD",
        25: "GP32/ADC4", 26: "GP31/ADC3", 27: "GP37", 28: "GND", 29: "GP44", 30: "GP38", 31: "GP33/ADC5",
        32: "GP13/ADC8", 33: "BLE_RF", 34: "GND"}
ic("RAK11720", "U",
   left=[(str(n), _RAK[n]) for n in range(1, 18)],
   right=[(str(n), _RAK[n]) for n in range(34, 17, -1)], hidden_stack=False)

# USB-C receptacle, USB 2.0 16-pin (power use only; Apollo3 has no USB).
ic("USB_C_16P", "J",
   left=[(["A4", "A9", "B4", "B9"], "VBUS"), (["A5"], "CC1"), (["B5"], "CC2"),
         (["A6", "B6"], "D+"), (["A7", "B7"], "D-"), (["A8"], "SBU1"), (["B8"], "SBU2")],
   right=[None] * 7,
   bottom=[(["A1", "A12", "B1", "B12"], "GND"), (["SH"], "SHIELD")])


def conn(name, n, names=None, mp=False, ref="J"):
    names = names or [f"Pin_{i}" for i in range(1, n + 1)]
    left = [(str(i + 1), names[i]) for i in range(n)]
    bottom = [("MP", "MP")] if mp else []
    return ic(name, ref, left=left, bottom=bottom, min_w=7.62)


conn("Conn_JST_PH_3_Bat", 3, ["BAT+", "GND", "NTC"], mp=True)
conn("Conn_JST_SH_6_Exp", 6, ["3V3_EXP", "GND", "TX", "RX", "SDA", "SCL"], mp=True)
conn("Conn_TC2030_SWD", 6, ["VCC", "SWDIO", "~{RESET}", "SWCLK", "GND", "SWO"])
conn("Conn_UART_Pads", 3, ["TX", "RX", "GND"], ref="J")
conn("Conn_UFL", 1, ["RF"], ref="J")
LIB["Conn_UFL"].units[1].append(Pin("2", "GND", 0, -2 * G, 90, G))  # shield
ic("Antenna", "AE", left=[("1", "FEED")], min_w=5.08)
# Chip antenna with a second, unconnected mounting pad (Johanson 2450AT18A100: pad 2 = NC).
ic("Antenna_Chip", "AE", left=[("1", "FEED"), ("2", "NC")], min_w=5.08)
