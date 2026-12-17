#!/usr/bin/env python3
"""Generate the Rev A board: apollo-mesh-nano.kicad_pcb (KiCad 8 format).

What it does:
  * 30 x 45 mm outline (BOARD_W x BOARD_H), 4-layer 0.8 mm stackup (placeholder until the fab's stackup is known)
  * every footprint from the schematic, with nets on its pads and the schematic UUID path,
    so KiCad's "Update PCB from Schematic" recognises all of them
  * RF parts, antennas, connectors and switches placed by hand (FIXED below)
  * every other part placed by a greedy connectivity placer: each part goes to the free spot
    nearest the pads it connects to, on its assigned side, with no courtyard overlaps
  * GND planes (L1, L2, L4), 3V3 plane (L3), antenna keepouts, Tag-Connect via keepout
  * preview/pcb.html with top and bottom placement views and the ratsnest

What it does NOT do: routing. That is the next step, done by hand in KiCad.

Run after gen.py:  python3 gen.py && python3 pcb.py [--cache DIR]
"""
from __future__ import annotations

import argparse
import copy
import html
import math
import os
import re
import sys
import uuid
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import design  # noqa: E402
import gen  # noqa: E402
from check_footprints import DEFAULT_CACHE, fp_path  # noqa: E402

OUT = os.path.abspath(os.path.join(HERE, ".."))
BOARD_W, BOARD_H = 30.0, 45.0          # mm. 30 x 40 fitted the parts but left no routing channels; see floorplan.md.
OX, OY = 100.0, 100.0                  # board origin on the KiCad page
NS = uuid.UUID("6a1f0c2e-9b3d-4e5f-8a7b-1c2d3e4f5a6b")


def U(*k):
    return str(uuid.uuid5(NS, "/".join(map(str, k))))


def f(v):
    s = f"{v:.4f}".rstrip("0").rstrip(".")
    return "0" if s in ("-0", "") else s


# ============================================================ quote-preserving s-expressions
class Q(str):
    """A quoted string atom."""


def sparse(text):
    toks = re.findall(r'"(?:\\.|[^"\\])*"|\(|\)|[^\s()"]+', text)
    stack, cur = [], []
    for t in toks:
        if t == "(":
            stack.append(cur)
            cur = []
        elif t == ")":
            done = cur
            cur = stack.pop()
            cur.append(done)
        elif t.startswith('"'):
            cur.append(Q(re.sub(r"\\(.)", lambda m: {"n": "\n"}.get(m.group(1), m.group(1)), t[1:-1])))
        else:
            cur.append(t)
    return cur[0]


def ser(x):
    if isinstance(x, list):
        return "(" + " ".join(ser(c) for c in x) + ")"
    if isinstance(x, Q):
        return '"' + x.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n") + '"'
    return str(x)


def kids(node, key):
    return [c for c in node if isinstance(c, list) and c and c[0] == key]


def kid(node, key):
    r = kids(node, key)
    return r[0] if r else None


# ============================================================ footprints
KEEP = {"descr", "tags", "attr", "fp_line", "fp_rect", "fp_circle", "fp_arc", "fp_poly", "fp_text", "pad",
        "model", "net_tie_pad_groups", "zone"}
SHAPES = {"fp_line", "fp_rect", "fp_circle", "fp_arc", "fp_poly"}
POINTS = {"at", "start", "end", "mid", "center", "xy"}


def strip_uuid(node):
    return [strip_uuid(c) if isinstance(c, list) else c for c in node if not (isinstance(c, list) and c and c[0] in ("uuid", "tstamp"))]


def load_lib(fpid, cache):
    lib, name = fpid.split(":", 1)
    path, err = fp_path(lib, name, cache)
    if err:
        raise SystemExit(f"{fpid}: {err}")
    t = sparse(open(path).read())
    items = []
    for c in t[2:]:
        if not (isinstance(c, list) and c and c[0] in KEEP):
            continue
        c = strip_uuid(c)
        if c[0] == "zone":   # footprint keepouts (U.FL, Tag-Connect): keep, minus KiCad 9+ tokens
            c = [x for x in c if not (isinstance(x, list) and x and x[0] in ("placement", "attr"))]
        if c[0] in SHAPES:  # KiCad 9+ writes (fill yes|no); KiCad 8 wants solid|none
            for fl in kids(c, "fill"):
                if len(fl) == 2 and fl[1] in ("yes", "no"):
                    fl[1] = "solid" if fl[1] == "yes" else "none"
        items.append(c)
    return items


def swap_side(layer):
    if layer.startswith("F."):
        return "B." + layer[2:]
    if layer.startswith("B."):
        return "F." + layer[2:]
    return layer


def mirror(node, axis="x"):
    """Mirror a footprint subtree and swap F/B layers: a bottom-side copy.
    axis "x": x -> -x (used for placement). axis "y": y -> -y, which is how KiCad flips a footprint;
    the board file uses that, with the footprint turned 180 degrees so the copper lands in the same place."""
    k = 1 if axis == "x" else 2
    out = []
    for c in node:
        if isinstance(c, list):
            c = mirror(c, axis)
            if c and c[0] in POINTS and len(c) >= 3 and not isinstance(c[1], list):
                c[k] = f(-float(c[k]))
            if c and c[0] == "offset" and len(c) == 3 and not isinstance(c[1], list):
                c[k] = f(-float(c[k]))
            if c and c[0] in ("layer", "layers"):
                c = [c[0]] + [Q(swap_side(l)) if isinstance(l, Q) else l for l in c[1:]]
        out.append(c)
    return out


def crt_bbox(items, side):
    layer = ("F" if side == "top" else "B") + ".CrtYd"
    pts = []
    for it in items:
        if it[0] in SHAPES and kid(it, "layer") and kid(it, "layer")[1] == layer:
            for k in ("start", "end", "mid", "center"):
                e = kid(it, k)
                if e:
                    pts.append((float(e[1]), float(e[2])))
            pp = kid(it, "pts")
            if pp:
                pts += [(float(a[1]), float(a[2])) for a in kids(pp, "xy")]
    if not pts:
        return None
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    return min(xs), min(ys), max(xs), max(ys)


def rot(x, y, R):
    """KiCad: positive angle = counter-clockwise on screen (Y points down)."""
    a = math.radians(R)
    return x * math.cos(a) + y * math.sin(a), -x * math.sin(a) + y * math.cos(a)


def rbbox(bb, R, X, Y):
    corners = [rot(x, y, R) for x in (bb[0], bb[2]) for y in (bb[1], bb[3])]
    xs, ys = [X + c[0] for c in corners], [Y + c[1] for c in corners]
    return min(xs), min(ys), max(xs), max(ys)


# ============================================================ parts and nets from the schematic design
class Part:
    def __init__(self, ref):
        self.ref, self.nets, self.units = ref, {}, []
        self.fp = self.value = self.sheet = None
        self.dnp, self.block = False, None
        self.unit_sheet = {}
        self.note = ""
        self.x = self.y = None
        self.R, self.side, self.fixed = 0, "bottom", False


def collect():
    gen.assign_refs()
    parts, order, nc_pins = {}, [], []
    net_sheets = defaultdict(set)
    for si, sh in enumerate(design.SHEETS):
        for b in sh.blocks:
            for p in b.parts:
                if p.ref not in parts:
                    parts[p.ref] = Part(p.ref)
                    order.append(p.ref)
                P = parts[p.ref]
                P.fp, P.value, P.dnp, P.sheet, P.block = p.fp, p.value, p.dnp, si, P.block or b.title
                P.units.append(p.unit)
                P.unit_sheet[p.unit] = si
                P.note = P.note or p.note
                for pin, n in p.nets.items():
                    if n == "NC":
                        nc_pins.append((p.ref, p.sym, p.unit, pin))
                for pin, n in p.nets.items():
                    if n != "NC":
                        P.nets[pin] = n
                        net_sheets[n].add(si)
    # KiCad net names: global labels keep their name, local labels get the sheet path.
    full = {}
    for n, s in net_sheets.items():
        full[n] = n if len(s) > 1 else f"/{design.SHEETS[next(iter(s))].name}/{n}"
    # Unused pins that the symbol stacks on one pin position (USB-C D+/D-) are joined in the
    # schematic, so give each such group its own net, as KiCad's netlist would.
    # Every unused pin gets KiCad's own net name, unconnected-(REF-PINNAME-PadN), so the board
    # matches what "Update PCB from Schematic" would write. Stacked unused pins share one net.
    from check import schematic_groups
    from symbols import LIB

    def kicad_nc_name(ref, sym, unit, pin):
        pname = next((pn.name for pn in LIB[sym].units[unit] if pn.num == pin), "")
        pname = "" if pname in ("", "~", pin) else pname.replace("/", "{slash}") + "-"
        return f"unconnected-({ref}-{pname}Pad{pin})"
    owner = {(r, pin): (sym, unit) for r, sym, unit, pin in nc_pins}
    stacked = {}
    for grp in schematic_groups():
        if all(pin not in parts[ref].nets for ref, pin in grp):
            first = sorted(grp)[0]
            for m in grp:
                stacked[m] = first
    for ref, sym, unit, pin in nc_pins:
        r0, p0 = stacked.get((ref, pin), (ref, pin))
        name = kicad_nc_name(r0, *owner[(r0, p0)], p0)
        parts[ref].nets[pin] = name
        full[name] = name
    return parts, order, full


def by_nets(parts, a, b):
    hits = [p for p in parts.values() if set(p.nets.values()) == {a, b} and len(p.nets) == 2]
    if len(hits) != 1:
        raise SystemExit(f"expected one part between {a} and {b}, found {[h.ref for h in hits]}")
    return hits[0].ref


# ============================================================ placement plan
# (x, y) board mm from the top-left corner, R degrees CCW, side. Top edge = LoRa end, bottom edge = USB-C.
def fixed_plan(parts):
    n = lambda a, b: by_nets(parts, a, b)  # noqa: E731
    return {
        # --- LoRa end: TI SWRA416 antenna across the top edge; feed pad ends up at (6.0, 12.9)
        "AE1": (15.0, 7.0, 0, "top"),
        "U1": (16.7, 22.9, 0, "top"),
        # --- LoRa RF chain, left strip, feed -> pi match -> SKY13351 -> DC block -> module pin 12
        n("LORA_FEED", "GND"): (3.2, 13.9, 0, "top"),
        n("LORA_M_IN", "LORA_FEED"): (5.3, 14.4, 90, "top"),
        n("LORA_M_IN", "GND"): (3.2, 15.9, 0, "top"),
        n("SW_OUT1", "LORA_M_IN"): (5.3, 16.4, 90, "top"),
        "U4": (5.3, 18.5, 0, "top"),
        n("RF_LORA", "SW_IN"): (7.0, 17.0, 270, "top"),
        n("SW_OUT2", "UFL_RF"): (4.0, 20.6, 270, "top"),
        "J3": (2.95, 24.2, 180, "top"),
        "D3": (6.1, 23.0, 90, "top"),
        # --- BLE: module pin 33 -> pi -> Johanson chip antenna on the right edge
        n("RF_BLE", "BLE_FEED"): (26.7, 18.4, 0, "top"),
        n("RF_BLE", "GND"): (26.5, 16.9, 0, "top"),
        n("BLE_FEED", "GND"): (28.8, 18.4, 90, "top"),
        "AE2": (28.2, 22.6, 270, "top"),
        # --- user interface, left edge
        "SW1": (2.35, 29.3, 90, "top"),      # side-actuated, plunger faces the left edge
        "D2": (6.3, 28.0, 90, "top"),
        # --- USB end
        "J2": (15.0, BOARD_H - 3.675, 0, "top"),  # footprint's PCB-edge line on the board edge
        "J4": (4.0, BOARD_H - 6.1, 0, "top"),
        "J5": (8.6, BOARD_H - 4.1, 0, "top"),
        "SW2": (3.8, BOARD_H - 2.1, 0, "top"),
        # --- bottom side
        "J1": (4.9, 19.0, 270, "bottom"),    # battery, opening faces the left edge
        "J6": (26.925, BOARD_H - 6.0, 90, "bottom"),  # expansion, opening faces the right edge
        "DIP1": (15.6, 19.6, 0, "bottom"),
    }


TOP_AUTO_REGION = (20.4, BOARD_H - 8.6, BOARD_W - 0.3, BOARD_H - 0.3)   # regulator corner, top side
TOP_AUTO = lambda p: p.block and (p.block.startswith("TPS63900") or p.block.startswith("Output, measurement")) \
    and not p.ref.startswith("R")  # noqa: E731  CFG resistors go underneath
KEEPOUTS = {  # name: (rect, refs allowed inside)
    "ANT1 keepout": ((0.0, 0.0, BOARD_W, 12.7), {"AE1"}),
    "AE2 keepout": ((26.0, 19.9, BOARD_W, 27.0), {"AE2"}),
}
EDGE_OK = {"J1": 1.0, "J2": 1.0, "J6": 1.0}   # connectors may overhang the edge by this much
BIG_NETS = {"GND", "3V3"}
# Routing room kept around each auto-placed part's courtyard (mm): ICs and transistors need escape
# channels for their pins, passives need room for a via and a track or two between them.
ROUTE_GAP = {"U": 0.9, "Q": 0.7, "": 0.5}
EDGE_INSET = 0.3   # auto-placed courtyards stay this far inside the outline (copper-to-edge is 0.25 mm)
# DIP legend on the bottom silkscreen (the DIP is on the bottom, under the battery door).
# ON for position 1 = U.FL (ANT_SEL high -> SKY13351 OUTPUT2). Every other position: ON enables.
LEGEND_RECT = (0.3, BOARD_H - 17.0, 7.8, BOARD_H - 9.0)   # left edge, clear of the Tag-Connect holes
LEGEND = "APOLLO NANO A\nDIP1  OFF=SAFE\n1 ON: U.FL ANT\n2 LiPo 4.2V\n3 CHARGE ON\n4 250mA\n5 EXP POWER\n6 LiFePO4 3.6V\nALL OFF:NO CHG"
ANCHOR = {}  # filled in place(): parts with no signal-net neighbours


# ============================================================ occupancy grid (0.1 mm, summed-area table)
G = 0.1
NX, NY = int(round(BOARD_W / G)), int(round(BOARD_H / G))


class Grid:
    def __init__(self):
        self.occ = [bytearray(NX) for _ in range(NY)]
        self.dirty = True

    def mark(self, x0, y0, x1, y1):
        i0, i1 = max(0, int(math.floor(x0 / G + 1e-6))), min(NX, int(math.ceil(x1 / G - 1e-6)))
        j0, j1 = max(0, int(math.floor(y0 / G + 1e-6))), min(NY, int(math.ceil(y1 / G - 1e-6)))
        for j in range(j0, j1):
            row = self.occ[j]
            row[i0:i1] = b"\x01" * max(0, i1 - i0)
        self.dirty = True

    def _sat(self):
        s = [[0] * (NX + 1) for _ in range(NY + 1)]
        for j in range(NY):
            acc, row, prev, cur = 0, self.occ[j], s[j], s[j + 1]
            for i in range(NX):
                acc += row[i]
                cur[i + 1] = prev[i + 1] + acc
        self.s, self.dirty = s, False

    def free(self, x0, y0, x1, y1):
        if x0 < -1e-6 or y0 < -1e-6 or x1 > BOARD_W + 1e-6 or y1 > BOARD_H + 1e-6:
            return False
        if self.dirty:
            self._sat()
        i0, i1 = int(math.floor(x0 / G + 1e-6)), int(math.ceil(x1 / G - 1e-6))
        j0, j1 = int(math.floor(y0 / G + 1e-6)), int(math.ceil(y1 / G - 1e-6))
        s = self.s
        return s[j1][i1] - s[j0][i1] - s[j1][i0] + s[j0][i0] == 0


def pad_list(items, R, X, Y):
    """[(pad number, global x, global y, type, drill)] for a placed footprint (items already side-adjusted)."""
    out = []
    for it in items:
        if it[0] != "pad":
            continue
        at = kid(it, "at")
        gx, gy = rot(float(at[1]), float(at[2]), R)
        dr = kid(it, "drill")
        drill = max(float(v) for v in dr[1:] if not isinstance(v, list) and v != "oval") if dr else 0.0
        out.append((it[1], X + gx, Y + gy, it[2], drill))
    return out


def place(parts, order, cache):
    lib = {}
    for ref in order:
        p = parts[ref]
        if p.fp not in lib:
            lib[p.fp] = load_lib(p.fp, cache)
    plan = fixed_plan(parts)
    grids = {"top": Grid(), "bottom": Grid()}
    placed_pads = defaultdict(list)    # net -> [(x, y)]
    for name, ((x0, y0, x1, y1), _) in KEEPOUTS.items():
        for g in grids.values():
            g.mark(x0, y0, x1, y1)
    grids["bottom"].mark(*LEGEND_RECT)

    def items_for(p):
        base = lib[p.fp]
        return base if p.side == "top" else mirror(base)

    def commit(p):
        it = items_for(p)
        bb = rbbox(crt_bbox(it, p.side), p.R, p.x, p.y)
        p.bbox = bb
        grids[p.side].mark(*bb)
        other_side = "bottom" if p.side == "top" else "top"
        ob = crt_bbox(it, other_side)          # e.g. the antenna's helix also has a bottom courtyard
        if ob:
            grids[other_side].mark(*rbbox(ob, p.R, p.x, p.y))
        for num, gx, gy, typ, drill in pad_list(it, p.R, p.x, p.y):
            if num in p.nets:
                placed_pads[p.nets[num]].append((gx, gy))
            if typ in ("thru_hole", "np_thru_hole"):   # holes block the other side too
                other = "bottom" if p.side == "top" else "top"
                r = drill / 2 + 0.35
                grids[other].mark(gx - r, gy - r, gx + r, gy + r)
        if p.ref == "J4":   # Tag-Connect NL alignment pins pass through the board
            grids["bottom"].mark(*bb)

    for ref, (x, y, R, side) in plan.items():
        p = parts[ref]
        p.x, p.y, p.R, p.side, p.fixed = x, y, R, side, True
        commit(p)

    # anchors for parts whose only nets are big rails
    u1 = parts["U1"]
    pin24 = [(gx, gy) for num, gx, gy, *_ in pad_list(lib[u1.fp], u1.R, u1.x, u1.y) if num == "24"][0]

    offsets = sorted(((dx * 0.2, dy * 0.2) for dx in range(-200, 201) for dy in range(-200, 201)),
                     key=lambda d: d[0] * d[0] + d[1] * d[1])

    auto = [parts[r] for r in order if not parts[r].fixed]
    auto.sort(key=lambda p: (0 if TOP_AUTO(p) else 1, 0 if p.ref[0] in "UQDJ" else 1, order.index(p.ref)))
    for p in auto:
        home = "top" if TOP_AUTO(p) else "bottom"
        pts = [pt for pin, n in p.nets.items() if n not in BIG_NETS for pt in placed_pads.get(n, [])]
        if not pts:
            pts = [pin24] if any(n == "3V3" for n in p.nets.values()) else [(15.0, 28.0)]
        ax = sum(x for x, _ in pts) / len(pts)
        ay = sum(y for _, y in pts) / len(pts)
        gap0 = ROUTE_GAP[p.ref[0]] if p.ref[0] in ROUTE_GAP else ROUTE_GAP[""]
        full = (EDGE_INSET, EDGE_INSET, BOARD_W - EDGE_INSET, BOARD_H - EDGE_INSET)
        # home side with full routing room, then the other side's free area, then less room
        attempts = [(home, TOP_AUTO_REGION if home == "top" else full, gap0)]
        if home == "bottom":
            attempts.append(("top", full, gap0))
        attempts += [(home, attempts[0][1], 0.3), ("top", full, 0.3)]
        done = False
        for side, region, gap in attempts:
            p.side = side
            bb0 = crt_bbox(items_for(p), side)
            g = grids[side]
            for dx, dy in offsets:
                cx, cy = round((ax + dx) / 0.1) * 0.1, round((ay + dy) / 0.1) * 0.1
                for R in (0, 90):
                    bb = rbbox(bb0, R, cx, cy)
                    if bb[0] < region[0] or bb[1] < region[1] or bb[2] > region[2] or bb[3] > region[3]:
                        continue
                    gb = (max(region[0], bb[0] - gap), max(region[1], bb[1] - gap),
                          min(region[2], bb[2] + gap), min(region[3], bb[3] + gap))
                    if g.free(*gb):
                        p.x, p.y, p.R = cx, cy, R
                        done = True
                        break
                if done:
                    break
            if done:
                break
        if not done:
            raise SystemExit(f"placer: no room for {p.ref} ({p.fp})")
        commit(p)
    return lib, items_for


# ============================================================ board file
LAYERS = """(layers
  (0 "F.Cu" signal) (1 "In1.Cu" signal "GND") (2 "In2.Cu" signal "PWR") (31 "B.Cu" signal)
  (32 "B.Adhes" user "B.Adhesive") (33 "F.Adhes" user "F.Adhesive") (34 "B.Paste" user) (35 "F.Paste" user)
  (36 "B.SilkS" user "B.Silkscreen") (37 "F.SilkS" user "F.Silkscreen") (38 "B.Mask" user) (39 "F.Mask" user)
  (40 "Dwgs.User" user "User.Drawings") (41 "Cmts.User" user "User.Comments") (42 "Eco1.User" user "User.Eco1")
  (43 "Eco2.User" user "User.Eco2") (44 "Edge.Cuts" user) (45 "Margin" user) (46 "B.CrtYd" user "B.Courtyard")
  (47 "F.CrtYd" user "F.Courtyard") (48 "B.Fab" user) (49 "F.Fab" user))"""

# Placeholder 4-layer 0.8 mm stackup, 1 oz on all four layers (In2 carries some power routing). Replace with the fab's numbers before sizing 50-ohm GCPW.
STACKUP = """(setup
  (stackup
    (layer "F.SilkS" (type "Top Silk Screen")) (layer "F.Paste" (type "Top Solder Paste"))
    (layer "F.Mask" (type "Top Solder Mask") (thickness 0.01))
    (layer "F.Cu" (type "copper") (thickness 0.035))
    (layer "dielectric 1" (type "prepreg") (thickness 0.1) (material "FR4") (epsilon_r 4.4) (loss_tangent 0.02))
    (layer "In1.Cu" (type "copper") (thickness 0.035))
    (layer "dielectric 2" (type "core") (thickness 0.44) (material "FR4") (epsilon_r 4.6) (loss_tangent 0.02))
    (layer "In2.Cu" (type "copper") (thickness 0.035))
    (layer "dielectric 3" (type "prepreg") (thickness 0.1) (material "FR4") (epsilon_r 4.4) (loss_tangent 0.02))
    (layer "B.Cu" (type "copper") (thickness 0.035))
    (layer "B.Mask" (type "Bottom Solder Mask") (thickness 0.01))
    (layer "B.Paste" (type "Bottom Solder Paste")) (layer "B.SilkS" (type "Bottom Silk Screen"))
    (copper_finish "ENIG") (dielectric_constraints no))
  (pad_to_mask_clearance 0)
  (allow_soldermask_bridges_in_footprints no))"""

SOLID_SHIELD = {"J2"}   # USB-C shell: through-hole shield pins join the GND pours solidly
SILK_REF = ()   # dense board: reference designators live on the fab layers (assembly drawing)


def footprint_sexpr(p, items, netid, full, sheet_uuids):
    side = "F" if p.side == "top" else "B"
    X, Y, R = OX + p.x, OY + p.y, (p.R if p.side == "top" else (p.R + 180) % 360)
    body = []
    for it in copy.deepcopy(items):
        if it[0] in ("pad", "fp_text"):
            at = kid(it, "at")
            a = float(at[3]) if len(at) > 3 else 0.0
            if p.side == "bottom":
                a = -a
            a = (a + R) % 360
            at[3:] = [f(a)] if a else []
        if it[0] == "fp_text" and p.side == "bottom":
            eff = kid(it, "effects")
            j = kid(eff, "justify")
            if j:
                j.append("mirror")
            else:
                eff.append(["justify", "mirror"])
        if it[0] == "pad" and it[1] in p.nets:
            n = full[p.nets[it[1]]]
            it.append(["net", str(netid[n]), Q(n)])
        if it[0] == "attr" and p.dnp:
            it.append("dnp")
        if it[0] == "pad" and p.ref in SOLID_SHIELD and it[2] == "thru_hole":
            it.append(["zone_connect", "2"])     # shield pins: solid to the ground pours
        if it[0] == "zone":    # footprint zone outlines are stored in board coordinates
            for xy in kids(kid(kid(it, "polygon"), "pts"), "xy"):
                gx, gy = rot(float(xy[1]), float(xy[2]), R)
                xy[1], xy[2] = f(X + gx), f(Y + gy)
            it.insert(1, ["uuid", Q(U("zone", p.ref, len(body)))])
        if it[0] in SHAPES or it[0] in ("pad", "fp_text"):
            it.append(["uuid", Q(U("item", p.ref, len(body)))])
        body.append(ser(it))
    bb = crt_bbox(items, p.side)
    mir = " (justify mirror)" if p.side == "bottom" else ""
    ref_layer = f"{side}.SilkS" if p.ref.rstrip("0123456789") in SILK_REF else f"{side}.Fab"
    small = 0.5 if ref_layer.endswith("SilkS") else 0.4

    def prop(name, val, x, y, layer, hide, size=1.0):
        h = " (hide yes)" if hide else ""
        return (f'(property {ser(Q(name))} {ser(Q(val))} (at {f(x)} {f(y)} {f(R)}) (layer "{layer}"){h} '
                f'(uuid "{U("prop", p.ref, name)}") (effects (font (size {f(size)} {f(size)}) (thickness {f(max(0.1, size * 0.15))})){mir}))')
    unit = min(p.units)
    si = p.unit_sheet[unit]
    path = f"/{sheet_uuids[si]}/{gen.U('sym', p.ref, unit)}"
    sh = design.SHEETS[si]
    head = [f'(footprint {ser(Q(p.fp))} (layer "{side}.Cu") (uuid "{U("fp", p.ref)}") (at {f(X)} {f(Y)} {f(R)})',
            prop("Reference", p.ref, 0, bb[1] - 0.35, ref_layer, False, small),
            prop("Value", p.value, 0, bb[3] + 0.35, f"{side}.Fab", True, 0.4),
            prop("Footprint", p.fp, 0, 0, f"{side}.Fab", True),
            prop("Datasheet", "", 0, 0, f"{side}.Fab", True),
            prop("Description", p.note, 0, 0, f"{side}.Fab", True),
            f'(path "{path}") (sheetname {ser(Q(sh.name))}) (sheetfile {ser(Q(sh.file))})']
    return "\n  ".join(head + body) + "\n)"


def rect_pts(x0, y0, x1, y1):
    return "(pts " + " ".join(f"(xy {f(OX + x)} {f(OY + y)})" for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1))) + ")"


def zone(net, name, layer, rect, zname, prio=0, pads=""):
    return (f'(zone (net {net}) (net_name {ser(Q(name))}) (layer "{layer}") (uuid "{U("zone", zname)}") (name {ser(Q(zname))}) '
            f'(hatch edge 0.5) (priority {prio}) (connect_pads {pads}(clearance 0.2)) (min_thickness 0.2) (filled_areas_thickness no) '
            f'(fill (thermal_gap 0.3) (thermal_bridge_width 0.3)) (polygon {rect_pts(*rect)}))')


def keepout(zname, layers, rect, tracks, vias, pour="not_allowed"):
    lay = " ".join(f'"{l}"' for l in layers)
    return (f'(zone (net 0) (net_name "") (layers {lay}) (uuid "{U("keepout", zname)}") (name {ser(Q(zname))}) '
            f'(hatch edge 0.5) (connect_pads (clearance 0)) (min_thickness 0.25) (filled_areas_thickness no) '
            f'(keepout (tracks {tracks}) (vias {vias}) (pads allowed) (copperpour {pour}) (footprints allowed)) '
            f'(fill (thermal_gap 0.5) (thermal_bridge_width 0.5)) (polygon {rect_pts(*rect)}))')


def write_board(parts, order, full, items_for, lib):
    def file_items(p):
        return lib[p.fp] if p.side == "top" else mirror(lib[p.fp], "y")
    # the file's convention must put every pad exactly where the placer put it
    for p in parts.values():
        if p.side == "bottom":
            a = sorted((n, round(x, 4), round(y, 4)) for n, x, y, *_ in pad_list(items_for(p), p.R, p.x, p.y))
            b = sorted((n, round(x, 4), round(y, 4)) for n, x, y, *_ in pad_list(file_items(p), (p.R + 180) % 360, p.x, p.y))
            assert a == b, f"{p.ref}: flip conventions disagree"
    sheet_uuids = [gen.U("sheetsym", sh.file) for sh in design.SHEETS]
    names = sorted(set(full.values()), key=lambda n: (n != "GND", n))
    netid = {n: i + 1 for i, n in enumerate(names)}
    L = ['(kicad_pcb (version 20240108) (generator "pcbnew") (generator_version "8.0")',
         "(general (thickness 0.8) (legacy_teardrops no))", '(paper "A4")',
         f'(title_block (title "Apollo Mesh Nano") (date "{gen.DATE}") (rev "A-place1") (comment 1 "{BOARD_W:g} x {BOARD_H:g} mm, 4 layers, 0.8 mm. Placement only: not routed."))',
         LAYERS, STACKUP, '(net 0 "")'] + [f"(net {netid[n]} {ser(Q(n))})" for n in names]
    for ref in order:
        p = parts[ref]
        L.append(footprint_sexpr(p, file_items(p), netid, full, sheet_uuids))
    L.append(f'(gr_rect (start {f(OX)} {f(OY)}) (end {f(OX + BOARD_W)} {f(OY + BOARD_H)}) (stroke (width 0.1) (type default)) '
             f'(fill none) (layer "Edge.Cuts") (uuid "{U("outline")}"))')
    lx, ly = (LEGEND_RECT[0] + LEGEND_RECT[2]) / 2, (LEGEND_RECT[1] + LEGEND_RECT[3]) / 2
    L.append(f'(gr_text {ser(Q(LEGEND))} (at {f(OX + lx)} {f(OY + ly)} 0) (layer "B.SilkS") (uuid "{U("legend")}") '
             f'(effects (font (size 0.5 0.5) (thickness 0.1)) (justify mirror)))')
    full_rect = (0.3, 0.3, BOARD_W - 0.3, BOARD_H - 0.3)
    g = netid["GND"]
    L += [zone(g, "GND", "In1.Cu", full_rect, "GND L2 (solid RF reference)"),
          zone(netid["3V3"], "3V3", "In2.Cu", full_rect, "3V3 L3"),
          # outer pours: SMD pads reach ground through their own vias (no thermal spokes to starve,
          # less tombstoning on 0402s); the pours are stitched to the planes by those same vias
          zone(g, "GND", "F.Cu", full_rect, "GND L1 pour", pads="thru_hole_only "),
          zone(g, "GND", "B.Cu", full_rect, "GND L4 pour", pads="thru_hole_only ")]
    for zname, (rect, _) in KEEPOUTS.items():
        L.append(keepout(zname + " inner", ["In1.Cu", "In2.Cu"], rect, "not_allowed", "not_allowed"))
        L.append(keepout(zname + " outer", ["F.Cu", "B.Cu"], rect, "allowed", "not_allowed"))
    j4 = parts["J4"]
    # Under the RAK11720: no top-side tracks or vias inside the pad ring (they would sit against the
    # module's underside); the GND pour still fills it, so the module sits on solid ground.
    u1 = parts["U1"]
    L.append(keepout("U1 underside", ["F.Cu"], (u1.x - 6.4, u1.y - 6.15, u1.x + 6.4, u1.y + 6.15),
                     "not_allowed", "not_allowed", pour="allowed"))
    L.append(keepout("TC2030 no vias", ["F.Cu", "In1.Cu", "In2.Cu", "B.Cu"], j4.bbox, "allowed", "not_allowed"))
    L.append(")")
    with open(os.path.join(OUT, "apollo-mesh-nano.kicad_pcb"), "w") as fh:
        fh.write("\n".join(L) + "\n")
    return netid


# ============================================================ preview
def mst_len(pts):
    if len(pts) < 2:
        return 0.0, []
    inn, edges, tot = {0}, [], 0.0
    best = {i: (math.dist(pts[0], pts[i]), 0) for i in range(1, len(pts))}
    while best:
        i = min(best, key=lambda k: best[k][0])
        d, j = best.pop(i)
        tot += d
        edges.append((pts[j], pts[i]))
        inn.add(i)
        for k in best:
            dk = math.dist(pts[i], pts[k])
            if dk < best[k][0]:
                best[k] = (dk, i)
    return tot, edges


RF_NETS = {"RF_LORA", "SW_IN", "SW_OUT1", "SW_OUT2", "LORA_M_IN", "LORA_FEED", "UFL_RF", "RF_BLE", "BLE_FEED"}
PWR_NETS = {"VBUS", "VSYS", "CHG_SYS", "CHG_BAT", "VBAT_IN", "BAT_CONN", "LX1", "LX2", "3V3_REG", "Q1_S"}


def preview(parts, order, items_for):
    S = 18  # px per mm
    pads_by_net = defaultdict(list)
    shapes = {"top": [], "bottom": []}
    for ref in order:
        p = parts[ref]
        it = items_for(p)
        for num, gx, gy, typ, drill in pad_list(it, p.R, p.x, p.y):
            if num in p.nets:
                pads_by_net[p.nets[num]].append((gx, gy))
        shapes[p.side].append((p, it))
    stats = []
    rats = []
    for n, pts in pads_by_net.items():
        tot, edges = mst_len(pts)
        stats.append((n, len(pts), tot))
        if n != "GND":
            rats += [(n, a, b) for a, b in edges]

    def svg(side):
        o = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{BOARD_W * S + 40}" height="{BOARD_H * S + 40}" '
             f'viewBox="-1 -1 {BOARD_W + 2} {BOARD_H + 2}" font-family="sans-serif">',
             f'<rect x="0" y="0" width="{BOARD_W}" height="{BOARD_H}" fill="#0d3b24" stroke="#ddd" stroke-width="0.08"/>']
        for zname, ((x0, y0, x1, y1), _) in KEEPOUTS.items():
            o.append(f'<rect x="{x0}" y="{y0}" width="{x1 - x0}" height="{y1 - y0}" fill="#5a2a5a" opacity="0.55"/>'
                     f'<text x="{(x0 + x1) / 2}" y="{y0 + 0.9}" font-size="0.7" fill="#f6c" text-anchor="middle">{zname}</text>')
        other = "bottom" if side == "top" else "top"
        for p, it in shapes[other]:   # ghost of the other side
            x0, y0, x1, y1 = p.bbox
            o.append(f'<rect x="{x0}" y="{y0}" width="{x1 - x0}" height="{y1 - y0}" fill="none" stroke="#6a8" stroke-width="0.04" stroke-dasharray="0.2 0.2"/>')
        for p, it in shapes[side]:
            x0, y0, x1, y1 = p.bbox
            col = "#ffd24a" if p.fixed else "#8fd3ff"
            o.append(f'<rect x="{x0}" y="{y0}" width="{x1 - x0}" height="{y1 - y0}" fill="none" stroke="{col}" stroke-width="0.06"/>')
            for pad in it:
                if pad[0] != "pad":
                    continue
                at, sz = kid(pad, "at"), kid(pad, "size")
                lx, ly = float(at[1]), float(at[2])
                a = float(at[3]) if len(at) > 3 else 0.0
                gx, gy = rot(lx, ly, p.R)
                w, h = float(sz[1]), float(sz[2])
                fill = "#888" if pad[2] == "np_thru_hole" else ("#e0b040" if pad[2] == "thru_hole" else "#c8463c")
                ang = -((-a if p.side == "bottom" else a) + p.R)
                if pad[3] == "circle":
                    o.append(f'<circle cx="{p.x + gx}" cy="{p.y + gy}" r="{w / 2}" fill="{fill}"/>')
                else:
                    o.append(f'<rect x="{-w / 2}" y="{-h / 2}" width="{w}" height="{h}" fill="{fill}" '
                             f'transform="translate({p.x + gx} {p.y + gy}) rotate({ang})"/>')
            fs = 0.9 if (x1 - x0) > 6 else 0.5
            o.append(f'<text x="{(x0 + x1) / 2}" y="{(y0 + y1) / 2 + fs * 0.35}" font-size="{fs}" fill="#fff" '
                     f'text-anchor="middle" stroke="#000" stroke-width="{fs * 0.08}" paint-order="stroke">{p.ref}</text>')
        for n, (ax, ay), (bx, by) in rats:
            col = "#ff4d4d" if n in RF_NETS else ("#ffa53a" if n in PWR_NETS else "#9ab")
            o.append(f'<line x1="{ax}" y1="{ay}" x2="{bx}" y2="{by}" stroke="{col}" stroke-width="0.05" opacity="0.8"/>')
        o.append("</svg>")
        return "".join(o)

    stats.sort(key=lambda s: -s[2])
    total = sum(s[2] for s in stats if s[0] != "GND")
    rf = [s for s in stats if s[0] in RF_NETS]
    rows = "".join(f"<tr><td>{html.escape(n)}</td><td>{k}</td><td>{t:.1f}</td></tr>" for n, k, t in stats[:15])
    rfrows = "".join(f"<tr><td>{html.escape(n)}</td><td>{k}</td><td>{t:.1f}</td></tr>" for n, k, t in sorted(rf))
    page = f"""<!doctype html><meta charset="utf-8"><title>Apollo Mesh Nano Rev A - placement</title>
<style>body{{font:14px system-ui,sans-serif;background:#16181c;color:#e8e8e8;margin:20px}}
h1{{font-size:20px}} .row{{display:flex;gap:24px;flex-wrap:wrap}} figure{{margin:0}}
figcaption{{margin:6px 0 10px;color:#bbb}} table{{border-collapse:collapse;margin-top:6px}}
td,th{{border:1px solid #333;padding:2px 8px;text-align:left}} .k span{{display:inline-block;width:12px;height:12px;margin:0 4px 0 12px;vertical-align:-1px}}</style>
<h1>Apollo Mesh Nano Rev A: first placement (not routed)</h1>
<p>Board {BOARD_W:g} × {BOARD_H:g} mm, 4 layers. {len(order)} parts: {sum(1 for p in parts.values() if p.side == 'top')} top, {sum(1 for p in parts.values() if p.side == 'bottom')} bottom.
Ratsnest (minimum spanning tree per net, GND omitted): {total:.0f} mm.</p>
<p class="k"><span style="background:#ffd24a"></span>hand-placed <span style="background:#8fd3ff"></span>auto-placed
<span style="background:#5a2a5a"></span>antenna keepout (all layers) <span style="background:#ff4d4d"></span>RF ratsnest
<span style="background:#ffa53a"></span>power ratsnest <span style="border:1px dashed #6a8"></span>other side's parts</p>
<div class="row"><figure><figcaption>Top side (L1)</figcaption>{svg('top')}</figure>
<figure><figcaption>Bottom side (L4), seen through the board from the top</figcaption>{svg('bottom')}</figure></div>
<div class="row"><div><h3>RF nets (mm of ratsnest)</h3><table><tr><th>net</th><th>pads</th><th>mm</th></tr>{rfrows}</table></div>
<div><h3>Longest nets</h3><table><tr><th>net</th><th>pads</th><th>mm</th></tr>{rows}</table></div></div>
"""
    with open(os.path.join(OUT, "preview", "pcb.html"), "w") as fh:
        fh.write(page)
    return total, rf


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cache", default=DEFAULT_CACHE)
    args = ap.parse_args()
    parts, order, full = collect()
    lib, items_for = place(parts, order, args.cache)
    netid = write_board(parts, order, full, items_for, lib)
    total, rf = preview(parts, order, items_for)
    top = sum(1 for p in parts.values() if p.side == "top")
    print(f"OK: {len(order)} footprints ({top} top, {len(order) - top} bottom), {len(netid)} nets, "
          f"ratsnest {total:.0f} mm; RF: " + ", ".join(f"{n} {t:.1f}" for n, _, t in sorted(rf)))


if __name__ == "__main__":
    main()
