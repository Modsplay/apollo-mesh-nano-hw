"""Custom footprints for parts not in the KiCad library (KiCad 8 .kicad_mod).

Every dimension comes from the manufacturer drawing cited in each footprint's descr.
Coordinates are mm, KiCad board convention (Y down), top view.
"""
from __future__ import annotations

import os
import uuid

NS = uuid.UUID("3c2e8f10-77aa-4b0e-8d5f-1f2e3d4c5b6a")
LIB = "apollo-mesh-nano"


def U(*k):
    return str(uuid.uuid5(NS, "/".join(map(str, k))))


def f(v):
    s = f"{v:.4f}".rstrip("0").rstrip(".")
    return "0" if s in ("-0", "") else s


class FP:
    def __init__(self, name, descr, tags):
        self.name, self.descr, self.tags = name, descr, tags
        self.items = []
        self.n = 0

    def _u(self):
        self.n += 1
        return U(self.name, self.n)

    def pad(self, num, x, y, w, h, shape="roundrect", paste=True):
        layers = '"F.Cu" "F.Paste" "F.Mask"' if paste else '"F.Cu" "F.Mask"'
        rr = " (roundrect_rratio 0.25)" if shape == "roundrect" else ""
        self.items.append(f'(pad "{num}" smd {shape} (at {f(x)} {f(y)}) (size {f(w)} {f(h)}) (layers {layers}){rr} (uuid "{self._u()}"))')

    def rect(self, layer, x1, y1, x2, y2, w=0.1):
        self.items.append(f'(fp_rect (start {f(x1)} {f(y1)}) (end {f(x2)} {f(y2)}) (stroke (width {f(w)}) (type solid)) (fill none) (layer "{layer}") (uuid "{self._u()}"))')

    def line(self, layer, x1, y1, x2, y2, w=0.12):
        self.items.append(f'(fp_line (start {f(x1)} {f(y1)}) (end {f(x2)} {f(y2)}) (stroke (width {f(w)}) (type solid)) (layer "{layer}") (uuid "{self._u()}"))')

    def circle(self, layer, cx, cy, r, w=0.12, fill=True):
        self.items.append(f'(fp_circle (center {f(cx)} {f(cy)}) (end {f(cx + r)} {f(cy)}) (stroke (width {f(w)}) (type solid)) (fill {"solid" if fill else "none"}) (layer "{layer}") (uuid "{self._u()}"))')

    def text(self, layer, x, y, s, size=0.5):
        self.items.append(f'(fp_text user "{s}" (at {f(x)} {f(y)} 0) (layer "{layer}") (uuid "{self._u()}") (effects (font (size {f(size)} {f(size)}) (thickness {f(size * 0.15)}))))')

    def body(self, w, h, crt_margin=0.25, pad_ext=None, silk=True, pin1=None):
        """Fab outline w x h centered; courtyard around body+pads; silk outline outside body."""
        self.rect("F.Fab", -w / 2, -h / 2, w / 2, h / 2)
        ex = pad_ext or (w / 2, h / 2)
        cx, cy = max(w / 2, ex[0]) + crt_margin, max(h / 2, ex[1]) + crt_margin
        self.rect("F.CrtYd", -cx, -cy, cx, cy, 0.05)
        if pin1:
            self.circle("F.SilkS", pin1[0], pin1[1], 0.1 if w < 3 else 0.3)
        return cx, cy

    def write(self, outdir, ref_y):
        txt = [f'(footprint "{self.name}" (version 20240108) (generator "pcbnew") (generator_version "8.0") (layer "F.Cu")',
               f'(descr "{self.descr}") (tags "{self.tags}")',
               f'(property "Reference" "REF**" (at 0 {f(-ref_y)} 0) (layer "F.SilkS") (uuid "{U(self.name, "ref")}") (effects (font (size 0.8 0.8) (thickness 0.12))))',
               f'(property "Value" "{self.name}" (at 0 {f(ref_y)} 0) (layer "F.Fab") (uuid "{U(self.name, "val")}") (effects (font (size 0.8 0.8) (thickness 0.12))))',
               "(attr smd)"] + self.items + [")"]
        with open(os.path.join(outdir, self.name + ".kicad_mod"), "w") as fh:
            fh.write("\n".join(txt) + "\n")


def swra416(outdir, cache=None):
    """TI SWRA416 868/915 MHz helical PCB antenna, derived from KiCad's RF_Antenna:Texas_SWRA416_868MHz_915MHz.

    The KiCad original draws the helix as net-less copper lines, so DRC reports them as shorting the
    feed pad and the stitching vias. The helix is one conductor from the feed (no ground leg), so
    here every copper stroke becomes an oval pad "1" of identical shape and every via a pad "1":
    one net, no false DRC errors, same copper.
    """
    import math
    from check import find, one, parse
    from check_footprints import DEFAULT_CACHE, fp_path
    src, err = fp_path("RF_Antenna", "Texas_SWRA416_868MHz_915MHz", cache or DEFAULT_CACHE)
    if err:
        raise SystemExit(f"SWRA416 source footprint: {err}")
    t = parse(open(src).read())
    fp = FP("TI_SWRA416_868-915MHz_PadCopper",
            "TI SWRA416 miniature helical PCB antenna 868/915 MHz (http://www.ti.com/lit/an/swra416/swra416.pdf). "
            "Derived from KiCad RF_Antenna:Texas_SWRA416_868MHz_915MHz with the helix copper as pads of pad 1",
            "antenna helical PCB 868 915 SWRA416")
    for p in find(t, "pad"):
        at, sz = one(p, "at"), one(p, "size")
        x, y = float(at[1]), float(at[2])
        if p[2] == "thru_hole":
            fp.items.append(f'(pad "1" thru_hole circle (at {f(x)} {f(y)}) (size {sz[1]} {sz[2]}) (drill {one(p, "drill")[1]}) '
                            f'(layers "*.Cu") (remove_unused_layers no) (uuid "{fp._u()}"))')
        else:  # feed: trapezoid, copper only (under solder mask, like the helix)
            rd = one(p, "rect_delta")
            fp.items.append(f'(pad "1" smd trapezoid (at {f(x)} {f(y)} {at[3] if len(at) > 3 else 0}) (size {sz[1]} {sz[2]}) '
                            f'(rect_delta {rd[1]} {rd[2]}) (layers "F.Cu") (uuid "{fp._u()}"))')
    for l in find(t, "fp_line"):
        layer = one(l, "layer")[1]
        (x1, y1), (x2, y2) = [(float(one(l, k)[1]), float(one(l, k)[2])) for k in ("start", "end")]
        w = float(one(one(l, "stroke"), "width")[1])
        if layer in ("F.Cu", "B.Cu"):
            L = math.hypot(x2 - x1, y2 - y1)
            ang = math.degrees(math.atan2(-(y2 - y1), x2 - x1))
            fp.items.append(f'(pad "1" smd oval (at {f((x1 + x2) / 2)} {f((y1 + y2) / 2)} {f(ang)}) (size {f(L + w)} {f(w)}) '
                            f'(layers "{layer}") (uuid "{fp._u()}"))')
        elif layer in ("F.Fab", "F.CrtYd", "B.CrtYd", "Cmts.User", "F.SilkS"):
            fp.line(layer, x1, y1, x2, y2, w)
    fp.text("Cmts.User", 0, -3.3, "KEEP-OUT: no copper or parts on any layer", 0.6)
    fp.write(outdir, 7.5)
    # all copper is pad copper and the part is not purchased
    path = os.path.join(outdir, fp.name + ".kicad_mod")
    txt = open(path).read().replace("(attr smd)", "(attr exclude_from_pos_files exclude_from_bom)")
    open(path, "w").write(txt)
    return fp.name


def build(outdir, cache=None):
    os.makedirs(outdir, exist_ok=True)
    names = [swra416(outdir, cache)]

    # ------------------------------------------------------------ RAK11720 (no-IPEX variant)
    # docs.rakwireless.com RAK11720 datasheet: "PCB footprint and recommendations" + pin illustration.
    # Body 15.5 x 15.0. Pads 0.7 x 1.8 at 1.0 mm pitch, extending 0.8 mm beyond the body edge.
    # Top: pins 1..12 right->left (pin 1 center 2.0 mm from right edge, pin 12 2.5 mm from left).
    # Left: 13..16 top->bottom, centers 8..11 mm from top. Bottom: 17..19 (2.5..4.5 mm from left),
    # 20..24 (9.5..13.5 mm). Right: 25..34 bottom->top, pin 25 center 4.0 mm from bottom.
    W, H, PL, PW, OUT = 15.5, 15.0, 1.8, 0.7, 0.8
    fp = FP("RAK11720_NoIPEX_15.5x15mm_P1.0mm",
            "RAKwireless RAK11720 Apollo3+SX1262 module, no-IPEX (RF pad) variant, 34 castellated pads, P1.0mm, "
            "https://docs.rakwireless.com/product-categories/wisduo/rak11720-module/datasheet/",
            "RAK11720 Apollo3 SX1262 LoRa BLE module")
    x0, y0 = -W / 2, -H / 2
    cy_top = y0 - OUT + PL / 2          # pad center for top row
    cy_bot = -cy_top
    cx_left = x0 - OUT + PL / 2
    cx_right = -cx_left
    for n in range(1, 13):
        fp.pad(str(n), x0 + 13.5 - (n - 1), cy_top, PW, PL, "rect")
    for i, n in enumerate(range(13, 17)):
        fp.pad(str(n), cx_left, y0 + 8.0 + i, PL, PW, "rect")
    for i, n in enumerate(range(17, 20)):
        fp.pad(str(n), x0 + 2.5 + i, cy_bot, PW, PL, "rect")
    for i, n in enumerate(range(20, 25)):
        fp.pad(str(n), x0 + 9.5 + i, cy_bot, PW, PL, "rect")
    for i, n in enumerate(range(25, 35)):
        fp.pad(str(n), cx_right, (H / 2 - 4.0) - i, PL, PW, "rect")
    fp.body(W, H, pad_ext=(W / 2 + OUT, H / 2 + OUT))
    # silkscreen: corner marks outside the pad rows + pin-1 dot near pin 1 (top-right)
    sx, sy = W / 2 + 0.15, H / 2 + 0.15
    for xs in (-1, 1):
        for ys in (-1, 1):
            fp.line("F.SilkS", xs * sx, ys * sy, xs * (sx - 0.9), ys * sy)
            fp.line("F.SilkS", xs * sx, ys * sy, xs * sx, ys * (sy - 0.9))
    fp.circle("F.SilkS", W / 2 - 1.2, -H / 2 - 1.35, 0.25)
    fp.text("F.Fab", 0, 0, "RAK11720", 1.0)
    fp.text("Cmts.User", 0, 1.6, "RF: pin 12 LoRa, pin 33 BLE - 50R GCPW", 0.5)
    fp.write(outdir, H / 2 + 2.0)
    names.append(fp.name)

    # ------------------------------------------------------------ SKY13351-378LF MLPD-6 1x1
    # Skyworks 201132I Fig. 12 (PCB layout footprint) + Fig. 2 (pinout, top view).
    # Pads 0.33 x 0.15, rows at 0.35 mm pitch, outer pad edge 0.65 mm from center -> pad center x = 0.485.
    # Pins CCW: 1 top-left, 2 mid-left (GND), 3 bottom-left, 4 bottom-right, 5 mid-right, 6 top-right.
    # Center exposed soldering area (~0.16 x 1.3 mm strip) is tied to pin 2 -> numbered "2".
    fp = FP("Skyworks_MLPD-6_1x1mm_P0.35mm",
            "Skyworks SKY13351-378LF MLPD-6 1x1mm, P0.35mm, footprint per datasheet 201132I Figure 12",
            "SKY13351 MLPD SPDT RF switch")
    px, pw, ph = 0.485, 0.33, 0.15
    for num, x, y in (("1", -px, -0.35), ("2", -px, 0), ("3", -px, 0.35),
                      ("4", px, 0.35), ("5", px, 0), ("6", px, -0.35)):
        fp.pad(num, x, y, pw, ph, "rect")
    fp.pad("2", 0, 0, 0.16, 1.30, "rect", paste=True)      # exposed paddle strip
    fp.pad("2", -0.20, 0, 0.26, 0.15, "rect", paste=False)  # neck joining pin 2 to paddle
    fp.body(1.0, 1.0, crt_margin=0.2, pad_ext=(0.65, 0.65))
    fp.circle("F.SilkS", -0.85, -0.55, 0.06)
    fp.write(outdir, 1.3)
    names.append(fp.name)

    # ------------------------------------------------------------ TPS22916 YFP DSBGA-4
    # TI SLVSDO5 land pattern example: 4x (0.23) NSMD pads, 0.4 mm pitch; body 0.78 x 0.78 (0.75-0.81).
    # Ball map (top view): A1 top-left VOUT, A2 top-right VIN, B1 bottom-left GND, B2 bottom-right ON.
    fp = FP("Texas_YFP0004_DSBGA-4_0.78x0.78mm_Layout2x2_P0.4mm",
            "TI YFP DSBGA-4 (TPS22916), 0.4mm pitch, 0.23mm NSMD pads per datasheet land pattern example",
            "DSBGA WCSP YFP TPS22916")
    for num, x, y in (("A1", -0.2, -0.2), ("A2", 0.2, -0.2), ("B1", -0.2, 0.2), ("B2", 0.2, 0.2)):
        fp.pad(num, x, y, 0.23, 0.23, "circle")
    fp.body(0.78, 0.78, crt_margin=0.25)
    fp.circle("F.SilkS", -0.6, -0.6, 0.05)
    fp.write(outdir, 1.1)
    names.append(fp.name)

    # ------------------------------------------------------------ UART test pads 1x3
    fp = FP("TestPads_1x03_P1.5mm_D1.0mm", "Three 1.0 mm round SMD test pads at 1.5 mm pitch (debug UART: TX, RX, GND)",
            "test pad uart")
    for i in range(3):
        fp.pad(str(i + 1), 0, (i - 1) * 1.5, 1.0, 1.0, "circle", paste=False)
    fp.rect("F.CrtYd", -0.75, -2.25, 0.75, 2.25, 0.05)
    fp.circle("F.SilkS", -1.0, -1.5, 0.12)
    fp.write(outdir, 3.0)
    names.append(fp.name)
    return names


if __name__ == "__main__":
    out = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", LIB + ".pretty"))
    print(build(out))
