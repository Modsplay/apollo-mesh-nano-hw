#!/usr/bin/env python3
"""Generate the Apollo Mesh Nano Rev A KiCad 8 project from design.py + symbols.py.

Outputs (in ../): apollo-mesh-nano.kicad_pro, apollo-mesh-nano.kicad_sch (root),
one .kicad_sch per sheet, apollo.kicad_sym + sym-lib-table, preview/*.svg,
netlist.md and bom-generated.csv.

Wiring style: every pin gets a short wire stub ending in a net label (local if the net
stays on one sheet, global otherwise). Connectivity is therefore exact and reviewable;
tidy the drawing into wired groups in KiCad as the layout matures.

Usage: python3 gen.py        (re-run after editing design.py; output is deterministic)
"""
from __future__ import annotations

import csv
import json
import os
import sys
import uuid
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from symbols import LIB, G  # noqa: E402
from design import NOT_IN_BOM, SHEETS, Part  # noqa: E402

PROJECT = "apollo-mesh-nano"
OUT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
NS = uuid.UUID("0b6f3c1e-5a2d-4f7e-9c41-a9e1d2b3c4d5")
DATE = "2026-12-16"
REV = "A-draft1"
FONT = "(effects (font (size 1.27 1.27)))"
FONT_HIDE = "(effects (font (size 1.27 1.27)) hide)"
CHAR_W = 1.05  # approx width of a 1.27 mm KiCad character, mm


def U(*k) -> str:
    return str(uuid.uuid5(NS, "/".join(map(str, k))))


def q(s: str) -> str:
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n") + '"'


def f(v: float) -> str:
    s = f"{v:.4f}".rstrip("0").rstrip(".")
    return "0" if s in ("-0", "") else s


def snap(v: float, g: float = G) -> float:
    return round(v / g) * g


# ===================================================================== board rules + net classes (.kicad_pro)
# Typical 4-layer prototype fab limits. Check them against your fab before routing.
BOARD_RULES = {"min_clearance": 0.1, "min_track_width": 0.1, "min_via_annular_width": 0.1,
               "min_via_diameter": 0.4, "min_through_hole_diameter": 0.2, "min_hole_clearance": 0.15,
               "min_hole_to_hole": 0.25, "min_copper_edge_clearance": 0.25, "min_silk_clearance": 0.0,
               "min_text_height": 0.5, "min_text_thickness": 0.08}


def _nc(name, clearance, track, via_d=0.45, via_drill=0.2):
    return {"name": name, "bus_width": 12, "clearance": clearance, "diff_pair_gap": 0.25,
            "diff_pair_via_gap": 0.25, "diff_pair_width": 0.2, "line_style": 0, "microvia_diameter": 0.3,
            "microvia_drill": 0.1, "pcb_color": "rgba(0, 0, 0, 0.000)", "schematic_color": "rgba(0, 0, 0, 0.000)",
            "track_width": track, "via_diameter": via_d, "via_drill": via_drill, "wire_width": 6}


# RF: 50-ohm GCPW on the placeholder stackup in pcb.py (0.1 mm L1-L2, er 4.4): width 0.2, gap 0.2
# (python3 tools/gcpw.py). The fab adjusts the width to its real stackup under impedance control.
NETCLASSES = [_nc("Default", 0.15, 0.15), _nc("Power", 0.15, 0.4, 0.6, 0.3), _nc("RF", 0.2, 0.2)]
NETCLASS_PATTERNS = (
    [{"netclass": "Power", "pattern": p} for p in
     ("VBUS", "VSYS", "CHG_SYS", "CHG_BAT", "3V3", "*VBAT_IN", "*BAT_CONN", "*LX1", "*LX2", "*3V3_REG", "*Q1_S", "GND")]
    + [{"netclass": "RF", "pattern": p} for p in
       ("RF_LORA", "RF_BLE", "*SW_IN", "*SW_OUT1", "*SW_OUT2", "*LORA_M_IN", "*LORA_FEED", "*UFL_RF", "*BLE_FEED")])


# ===================================================================== references
def assign_refs():
    counters = defaultdict(int)
    for sh in SHEETS:
        for b in sh.blocks:
            for p in b.parts:
                if p.ref.endswith("?"):
                    pre = p.ref[:-1]
                    counters[pre] += 1
                    p.ref = f"{pre}{counters[pre]}"


# ===================================================================== geometry per part
OUTWARD = {0: (-1, 0), 180: (1, 0), 90: (0, 1), 270: (0, -1)}   # schematic coords (Y down)
LABEL_ANG = {(-1, 0): 180, (1, 0): 0, (0, -1): 90, (0, 1): 270}


class Placed:
    def __init__(self, part: Part, sheet_idx: int, global_nets: set[str]):
        self.p = part
        self.sym = LIB[part.sym]
        self.sheet_idx = sheet_idx
        self.pins = self.sym.units[part.unit]
        self.global_nets = global_nets
        self.ox = self.oy = 0.0
        # group pins by location (stacked pins share a stub)
        groups: dict[tuple, list] = defaultdict(list)
        for pin in self.pins:
            groups[(pin.x, pin.y, pin.ang)].append(pin)
        self.groups = []
        for (x, y, ang), pins in groups.items():
            nets = {part.nets.get(pn.num) for pn in pins}
            if None in nets:
                missing = [pn.num for pn in pins if pn.num not in part.nets]
                raise SystemExit(f"{part.ref} unit {part.unit}: pin(s) {missing} unassigned")
            if len(nets) != 1:
                raise SystemExit(f"{part.ref}: stacked pins at ({x},{y}) map to different nets {nets}")
            self.groups.append((x, y, ang, nets.pop(), pins))
        valid = {pn.num for pn in self.pins}
        bad = set(part.nets) - valid
        if bad:
            raise SystemExit(f"{part.ref} unit {part.unit}: nets given for non-existent pins {bad}")

    # --- relative geometry (origin at 0,0; schematic coords) ---
    def label_len(self, net):
        return len(net) * CHAR_W + (3.2 if net in self.global_nets else 0.8)

    def rel_items(self):
        """Yield ('stub', x0,y0,x1,y1, net, (dx,dy)) or ('nc', x, y) in relative schematic coords."""
        for x, y, ang, net, _ in self.groups:
            sx, sy = x, -y
            if net == "NC":
                yield ("nc", sx, sy)
                continue
            dx, dy = OUTWARD[ang]
            yield ("stub", sx, sy, sx + dx * G, sy + dy * G, net, (dx, dy))

    def text_items(self):
        s, p = self.sym, self.p
        x1, y1, x2, y2 = s.body  # lib coords, y up
        val = p.value + (" (DNP)" if p.dnp else "")
        if s.kind == "two":
            return [("ref", x2 + 1.27, -0.635, p.ref, "left"), ("val", x2 + 1.27, 1.905, val, "left")]
        if s.kind == "fet":
            return [("ref", x2 + 0.8, -0.635, p.ref, "left"), ("val", x2 + 0.8, 1.905, val, "left")]
        if s.kind == "h2":
            return [("ref", 0, -y2 - 1.27, p.ref, "center"), ("val", 0, -y1 + 2.8, val, "center")]
        return [("ref", x1, -y2 - 3.81, p.ref, "left"), ("val", x1, -y2 - 1.27, val, "left")]

    def bbox(self):
        x1, y1, x2, y2 = self.sym.body
        xs, ys = [x1, x2], [-y1, -y2]
        for it in self.rel_items():
            if it[0] == "nc":
                xs += [it[1] - 1, it[1] + 1]; ys += [it[2] - 1, it[2] + 1]
                continue
            _, a, b, c, d, net, (dx, dy) = it
            L = self.label_len(net)
            xs += [a, c + dx * L]; ys += [b, d + dy * L]
            if dx == 0:
                xs += [c - 1.6, c + 1.6]
            else:
                ys += [d - 1.6, d + 1.0]
        for _, tx, ty, txt, just in self.text_items():
            w = len(txt) * CHAR_W
            if just == "center":
                xs += [tx - w / 2, tx + w / 2]
            else:
                xs += [tx, tx + w]
            ys += [ty - 1.4, ty + 0.4]
        return min(xs), min(ys), max(xs), max(ys)


# ===================================================================== layout
def wrap(text: str, width_mm: float) -> str:
    maxc = max(30, int(width_mm / 1.25))
    out, line = [], ""
    for w in text.split():
        if len(line) + len(w) + 1 > maxc:
            out.append(line)
            line = w
        else:
            line = (line + " " + w).strip()
    if line:
        out.append(line)
    return "\n".join(out)


def pack_block(placed: list[Placed], maxw: float):
    """Place parts left-to-right, wrapping rows. Returns relative (w, h)."""
    x = y = 0.0
    row_h = 0.0
    w = 0.0
    for pl in placed:
        bx1, by1, bx2, by2 = pl.bbox()
        bw, bh = bx2 - bx1, by2 - by1
        if x > 0 and x + bw > maxw:
            x = 0.0
            y += row_h + 5.08
            row_h = 0.0
        pl.ox = snap(x - bx1)
        pl.oy = snap(y - by1)
        x = pl.ox + bx2 + 5.08
        w = max(w, pl.ox + bx2)
        row_h = max(row_h, pl.oy + by2 - y)
    return w, y + row_h


PAPERS = {"A3": (420.0, 297.0), "A2": (594.0, 420.0), "A1": (841.0, 594.0)}


def layout_sheet(sheet, placed_blocks):
    for paper in ("A3", "A2", "A1"):
        pw, ph = PAPERS[paper]
        xmin, xmax, ymin, ymax = 15.24, pw - 15.24, 22.86, ph - 45.0
        block_maxw = min(200.0, xmax - xmin)
        sizes = []
        for blk, placed in placed_blocks:
            w, h = pack_block(placed, block_maxw)
            note = wrap(blk.note, max(w, 60)) if blk.note else ""
            nlines = note.count("\n") + 1 if note else 0
            sizes.append((max(w, len(blk.title) * 1.6, 60 if note else 0), h, note, nlines))
        # shelf packing of blocks
        cx, cy, shelf_h = xmin, ymin, 0.0
        pos = []
        ok = True
        for (w, h, note, nl) in sizes:
            tot_h = 6.35 + h + (2.54 + nl * 2.0 if nl else 0) + 7.62
            if cx > xmin and cx + w > xmax:
                cx, cy = xmin, cy + shelf_h
                shelf_h = 0.0
            pos.append((cx, cy, w, h, note))
            cx += w + 12.7
            shelf_h = max(shelf_h, tot_h)
            if cy + tot_h > ymax:
                ok = False
        if ok:
            return paper, pos
    return "A1", pos


# ===================================================================== s-expression writers
def sym_lib_sexpr(s, libname=True) -> str:
    name = f"apollo:{s.name}" if libname else s.name
    out = [f"(symbol {q(name)}"]
    if not s.show_pin_numbers:
        out.append("(pin_numbers hide)")
    out.append("(pin_names (offset 0.508))" if s.show_pin_names else "(pin_names (offset 0) hide)")
    out.append("(exclude_from_sim no) (in_bom yes) (on_board yes)")
    out.append(f"(property \"Reference\" {q(s.ref)} (at 0 0 0) {FONT})")
    out.append(f"(property \"Value\" {q(s.name)} (at 0 0 0) {FONT})")
    for k in ("Footprint", "Datasheet", "Description"):
        out.append(f"(property {q(k)} \"\" (at 0 0 0) {FONT_HIDE})")
    g = [f"(symbol {q(s.name + '_0_1')}"]
    for prim in s.gfx:
        if prim[0] == "rect":
            _, a, b, c, d = prim
            fill = "background" if s.kind == "ic" else "none"
            g.append(f"(rectangle (start {f(a)} {f(b)}) (end {f(c)} {f(d)}) (stroke (width 0.254) (type default)) (fill (type {fill})))")
        elif prim[0] == "poly":
            pts = " ".join(f"(xy {f(x)} {f(y)})" for x, y in prim[1])
            fill = "outline" if prim[2] else "none"
            g.append(f"(polyline (pts {pts}) (stroke (width 0.254) (type default)) (fill (type {fill})))")
        elif prim[0] == "circle":
            _, cx, cy, r = prim
            g.append(f"(circle (center {f(cx)} {f(cy)}) (radius {f(r)}) (stroke (width 0.254) (type default)) (fill (type none)))")
    g.append(")")
    out.append(" ".join(g))
    for u, pins in s.units.items():
        ps = [f"(symbol {q(f'{s.name}_{u}_1')}"]
        for pn in pins:
            hide = " hide" if pn.hidden else ""
            ps.append(f"(pin passive line (at {f(pn.x)} {f(pn.y)} {pn.ang}) (length {f(pn.length)}){hide} "
                      f"(name {q(pn.name)} {FONT}) (number {q(pn.num)} {FONT}))")
        ps.append(")")
        out.append(" ".join(ps))
    out.append(")")
    return "\n  ".join(out)


def header(file_uuid, paper, title, page_comment=""):
    return [f'(kicad_sch (version 20231120) (generator "eeschema") (generator_version "8.0")',
            f"(uuid {q(file_uuid)})", f"(paper {q(paper)})",
            f"(title_block (title {q(title)}) (date {q(DATE)}) (rev {q(REV)}) (company \"Apollo Mesh Nano (open hardware)\")"
            f" (comment 1 {q('Generated by hardware/rev-a/kicad/gen/gen.py - edit design.py, not this file')})"
            f" (comment 2 {q(page_comment)}))"]


# ===================================================================== main build
def build():
    assign_refs()
    # nets per sheet -> globals
    net_sheets = defaultdict(set)
    for i, sh in enumerate(SHEETS):
        for b in sh.blocks:
            for p in b.parts:
                for n in p.nets.values():
                    if n != "NC":
                        net_sheets[n].add(i)
    global_nets = {n for n, s in net_sheets.items() if len(s) > 1}

    root_uuid = U("root")
    sheet_uuids = [U("sheetsym", sh.file) for sh in SHEETS]
    used_syms = sorted({p.sym for sh in SHEETS for b in sh.blocks for p in b.parts})

    netconn = defaultdict(list)      # net -> [(ref, pin)]
    all_placed = []
    svg_pages = []
    refunits = set()

    for si, sh in enumerate(SHEETS):
        placed_blocks = [(b, [Placed(p, si, global_nets) for p in b.parts]) for b in sh.blocks]
        paper, pos = layout_sheet(sh, placed_blocks)
        file_uuid = U("file", sh.file)
        path = f"/{root_uuid}/{sheet_uuids[si]}"
        lines = header(file_uuid, paper, f"Apollo Mesh Nano Rev A - {sh.title}", "; ".join(sh.notes))
        lines.append("(lib_symbols\n  " + "\n  ".join(
            sym_lib_sexpr(LIB[n]) for n in sorted({p.sym for b in sh.blocks for p in b.parts})) + "\n)")
        svg = {"paper": paper, "title": sh.title, "items": []}
        points = {}  # (x,y) -> net, for collision checks

        def claim(x, y, net, what):
            k = (round(x, 3), round(y, 3))
            if k in points and points[k] != net:
                raise SystemExit(f"{sh.file}: point {k} shared by {points[k]} and {net} ({what})")
            points[k] = net

        for (blk, placed), (bx, by, bw, bh, note) in zip(placed_blocks, pos):
            lines.append(f"(text {q(blk.title)} (exclude_from_sim no) (at {f(bx)} {f(by + 3.0)} 0) "
                         f"(effects (font (size 2 2) (thickness 0.4) bold) (justify left bottom)) (uuid {q(U('t', sh.file, blk.title))}))")
            svg["items"].append(("title", bx, by + 3.0, blk.title))
            top = by + 6.35
            if note:
                ny = top + bh + 3.81
                lines.append(f"(text {q(note)} (exclude_from_sim no) (at {f(bx)} {f(ny)} 0) "
                             f"(effects (font (size 1.27 1.27) italic) (justify left top)) (uuid {q(U('n', sh.file, blk.title))}))")
                svg["items"].append(("note", bx, ny, note))
            svg["items"].append(("frame", bx - 2.54, by - 1.27, bw + 5.08,
                                 6.35 + bh + (3.81 + (note.count(chr(10)) + 1) * 2.0 if note else 2.54) + 2.54))
            for pl in placed:
                p = pl.p
                X, Y = snap(bx + pl.ox), snap(top + pl.oy)
                key = (p.ref, p.unit)
                if key in refunits:
                    raise SystemExit(f"duplicate {key}")
                refunits.add(key)
                all_placed.append((sh, pl, X, Y))
                inst = [f"(symbol (lib_id {q('apollo:' + p.sym)}) (at {f(X)} {f(Y)} 0) (unit {p.unit})",
                        f"(exclude_from_sim no) (in_bom {'no' if p.fp in NOT_IN_BOM else 'yes'}) (on_board yes)", f"(dnp {'yes' if p.dnp else 'no'})",
                        f"(uuid {q(U('sym', p.ref, p.unit))})"]
                for kind, tx, ty, txt, just in pl.text_items():
                    j = "" if just == "center" else f" (justify {just})"
                    prop = "Reference" if kind == "ref" else "Value"
                    value = txt if kind == "ref" else p.value
                    inst.append(f"(property {q(prop)} {q(value)} (at {f(X + tx)} {f(Y + ty)} 0) (effects (font (size 1.27 1.27)){j}))")
                inst.append(f"(property \"Footprint\" {q(p.fp)} (at {f(X)} {f(Y)} 0) {FONT_HIDE})")
                inst.append(f"(property \"Datasheet\" \"\" (at {f(X)} {f(Y)} 0) {FONT_HIDE})")
                inst.append(f"(property \"Description\" {q(p.note)} (at {f(X)} {f(Y)} 0) {FONT_HIDE})")
                for pn in pl.pins:
                    inst.append(f"(pin {q(pn.num)} (uuid {q(U('pin', p.ref, p.unit, pn.num))}))")
                inst.append(f"(instances (project {q(PROJECT)} (path {q(path)} (reference {q(p.ref)}) (unit {p.unit}))))")
                inst.append(")")
                lines.append(" ".join(inst))
                svg["items"].append(("sym", pl, X, Y))
                for x, y, ang, net, pins in pl.groups:
                    for pn in pins:
                        if net != "NC":
                            netconn[net].append((p.ref, pn.num, sh.name))
                for it in pl.rel_items():
                    if it[0] == "nc":
                        claim(X + it[1], Y + it[2], f"NC:{p.ref}", "nc")
                        lines.append(f"(no_connect (at {f(X + it[1])} {f(Y + it[2])}) (uuid {q(U('nc', p.ref, p.unit, it[1], it[2]))}))")
                        svg["items"].append(("nc", X + it[1], Y + it[2]))
                        continue
                    _, a, b, c, d, net, (dx, dy) = it
                    x0, y0, x1, y1 = X + a, Y + b, X + c, Y + d
                    claim(x0, y0, net, f"{p.ref} pin")
                    claim(x1, y1, net, f"{p.ref} stub")
                    wid = U("w", p.ref, p.unit, a, b)
                    lines.append(f"(wire (pts (xy {f(x0)} {f(y0)}) (xy {f(x1)} {f(y1)})) (stroke (width 0) (type default)) (uuid {q(wid)}))")
                    ang = LABEL_ANG[(dx, dy)]
                    just = "left" if ang in (0, 90) else "right"
                    lid = U("l", p.ref, p.unit, a, b)
                    if net in global_nets:
                        lines.append(f"(global_label {q(net)} (shape passive) (at {f(x1)} {f(y1)} {ang}) (fields_autoplaced yes) "
                                     f"(effects (font (size 1.27 1.27)) (justify {just})) (uuid {q(lid)}) "
                                     f"(property \"Intersheetrefs\" \"${{INTERSHEET_REFS}}\" (at {f(x1)} {f(y1)} 0) "
                                     f"(effects (font (size 1.27 1.27)) (justify {just}) hide)))")
                    else:
                        lines.append(f"(label {q(net)} (at {f(x1)} {f(y1)} {ang}) (fields_autoplaced yes) "
                                     f"(effects (font (size 1.27 1.27)) (justify {just} bottom)) (uuid {q(lid)}))")
                    svg["items"].append(("wire", x0, y0, x1, y1))
                    svg["items"].append(("label", x1, y1, ang, net, net in global_nets))
        lines.append(")")
        with open(os.path.join(OUT, sh.file), "w") as fh:
            fh.write("\n".join(lines) + "\n")
        svg_pages.append((sh, svg))

    # ---------------- root sheet
    lines = header(root_uuid, "A3", "Apollo Mesh Nano Rev A - top level",
                   "RAK11720 (Apollo3 Blue + SX1262) MeshCore companion")
    lines.append("(lib_symbols)")
    for i, sh in enumerate(SHEETS):
        x, y = 25.4 + (i % 3) * 127.0, 50.8 + (i // 3) * 50.8
        w, h = 101.6, 25.4
        lines.append(f"(sheet (at {f(x)} {f(y)}) (size {f(w)} {f(h)}) (fields_autoplaced yes) "
                     f"(stroke (width 0.1524) (type solid)) (fill (color 0 0 0 0.0000)) (uuid {q(sheet_uuids[i])}) "
                     f"(property \"Sheetname\" {q(sh.name)} (at {f(x)} {f(y - 0.7)} 0) (effects (font (size 1.5 1.5)) (justify left bottom))) "
                     f"(property \"Sheetfile\" {q(sh.file)} (at {f(x)} {f(y + h + 0.6)} 0) (effects (font (size 1.27 1.27)) (justify left top))) "
                     f"(instances (project {q(PROJECT)} (path {q('/' + root_uuid)} (page {q(str(i + 2))})))))")
        lines.append(f"(text {q(sh.title)} (exclude_from_sim no) (at {f(x + 2.54)} {f(y + 12.7)} 0) "
                     f"(effects (font (size 1.5 1.5)) (justify left)) (uuid {q(U('rt', i))}))")
    summary = ("Apollo Mesh Nano Rev A - module-based MeshCore companion. 30x45 mm board (25x35 did not fit; 30x40 left no routing room), 4 layers, 0.8 mm.\n"
               "Power: USB-C -> BQ25185 -> ideal-diode OR (LM66100 x2) -> TPS63900 3.3 V.\n"
               "Battery: one JST-PH input for LiPo / LiFePO4 / 2xAA. All DIP OFF = no charging (alkaline-safe).\n"
               "DIP1 positions: 1 ANT int/ext | 2 4.2V LiPo | 3 charge path | 4 250mA | 5 expansion power | 6 3.6V LiFePO4.\n"
               "Cross-sheet nets use global labels. Custom footprints: apollo-mesh-nano.pretty (RAK11720, SKY13351, TPS22916, UART pads).")
    lines.append(f"(text {q(summary)} (exclude_from_sim no) (at 25.4 165.1 0) (effects (font (size 1.5 1.5)) (justify left top)) (uuid {q(U('summary'))}))")
    lines.append("(sheet_instances (path \"/\" (page \"1\")))")
    lines.append(")")
    with open(os.path.join(OUT, f"{PROJECT}.kicad_sch"), "w") as fh:
        fh.write("\n".join(lines) + "\n")

    # ---------------- project, library, lib table
    pro = {"meta": {"filename": f"{PROJECT}.kicad_pro", "version": 1},
           "sheets": [[root_uuid, "Root"]] + [[sheet_uuids[i], sh.name] for i, sh in enumerate(SHEETS)],
           "schematic": {"legacy_lib_dir": "", "legacy_lib_list": []},
           "board": {"design_settings": {"rules": BOARD_RULES}},
           "net_settings": {"classes": NETCLASSES, "meta": {"version": 3},
                            "netclass_patterns": NETCLASS_PATTERNS}}
    with open(os.path.join(OUT, f"{PROJECT}.kicad_pro"), "w") as fh:
        json.dump(pro, fh, indent=2)
    with open(os.path.join(OUT, "apollo.kicad_sym"), "w") as fh:
        fh.write('(kicad_symbol_lib (version 20231120) (generator "kicad_symbol_editor") (generator_version "8.0")\n  ')
        fh.write("\n  ".join(sym_lib_sexpr(LIB[n], libname=False) for n in used_syms))
        fh.write("\n)\n")
    import footprints
    footprints.build(os.path.join(OUT, f"{footprints.LIB}.pretty"), os.environ.get("APOLLO_FP_CACHE"))
    # Custom DRC rules (KiCad reads <project>.kicad_dru)
    with open(os.path.join(OUT, f"{PROJECT}.kicad_dru"), "w") as fh:
        fh.write('(version 1)\n'
                 '# Board setup allows 0.15 mm hole clearance only so this file can grant it to one footprint.\n'
                 '(rule "hole clearance" (constraint hole_clearance (min 0.25)))\n'
                 '# GCT USB4105 land pattern: its locating pegs sit 0.194 mm from the A1/A12/B1/B12 pads.\n'
                 '(rule "USB4105 pegs" (condition "A.memberOfFootprint(\'J2\') && B.memberOfFootprint(\'J2\')")\n'
                 '  (constraint hole_clearance (min 0.15)))\n')
    with open(os.path.join(OUT, "fp-lib-table"), "w") as fh:
        fh.write(f'(fp_lib_table\n  (version 7)\n  (lib (name "{footprints.LIB}")(type "KiCad")(uri "${{KIPRJMOD}}/{footprints.LIB}.pretty")(options "")(descr "Apollo Mesh Nano custom footprints"))\n)\n')
    with open(os.path.join(OUT, "sym-lib-table"), "w") as fh:
        fh.write('(sym_lib_table\n  (version 7)\n  (lib (name "apollo")(type "KiCad")(uri "${KIPRJMOD}/apollo.kicad_sym")(options "")(descr "Apollo Mesh Nano symbols"))\n)\n')

    # ---------------- connectivity checks
    problems = []
    for net, conns in netconn.items():
        if len(conns) < 2:
            problems.append(f"net {net} has only {len(conns)} connection(s): {conns}")
    if problems:
        raise SystemExit("ERC-lite failed:\n  " + "\n  ".join(problems))

    # ---------------- reports
    with open(os.path.join(OUT, "netlist.md"), "w") as fh:
        fh.write("# Rev A netlist (generated)\n\nEvery net, with each connected `REF.pin`. Generated by `gen/gen.py`.\n\n")
        fh.write("| Net | Scope | Connections |\n|---|---|---|\n")
        for net in sorted(netconn, key=lambda n: (n != "GND", n)):
            scope = "global" if net in global_nets else SHEETS[list(net_sheets[net])[0]].name
            conns = ", ".join(sorted({f"{r}.{p}" for r, p, _ in netconn[net]}))
            fh.write(f"| `{net}` | {scope} | {conns} |\n")
    bom = defaultdict(list)
    for sh, pl, X, Y in all_placed:
        p = pl.p
        if p.fp in NOT_IN_BOM:
            continue
        k = (p.sym, p.value, p.fp, p.dnp)
        if p.ref not in bom[k]:
            bom[k].append(p.ref)
    with open(os.path.join(OUT, "bom-generated.csv"), "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["Refs", "Qty", "Value", "Symbol", "Footprint", "DNP"])
        for (sym, val, fp, dnp), refs in sorted(bom.items(), key=lambda kv: kv[1][0]):
            w.writerow([" ".join(refs), len(refs), val, sym, fp, "DNP" if dnp else ""])

    from render_svg import render
    os.makedirs(os.path.join(OUT, "preview"), exist_ok=True)
    for sh, svg in svg_pages:
        with open(os.path.join(OUT, "preview", sh.file.replace(".kicad_sch", ".svg")), "w") as fh:
            fh.write(render(svg, PAPERS))

    nparts = len({pl.p.ref for _, pl, _, _ in all_placed})
    print(f"OK: {len(SHEETS)} sheets, {nparts} parts, {len(netconn)} nets "
          f"({len(global_nets)} cross-sheet), papers: " + ", ".join(s["paper"] for _, s in svg_pages))


if __name__ == "__main__":
    build()
