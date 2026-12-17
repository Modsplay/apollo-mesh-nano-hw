#!/usr/bin/env python3
"""Independent placement check of apollo-mesh-nano.kicad_pcb (reads only the board and schematic files).

  1. pad connectivity on the board == schematic connectivity (as pin groupings, name-independent)
  2. every footprint links to a schematic symbol (UUID path), and every symbol has a footprint
  3. no courtyard overlaps on the same side
  4. courtyards inside the outline (listed edge connectors may overhang)
  5. nothing inside an antenna keepout except that antenna
  6. no plated/non-plated hole under a footprint on the other side
  7. stackup thickness and layer count
Exit 1 on any failure.
"""
from __future__ import annotations

import glob
import math
import os
import sys
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.abspath(os.path.join(HERE, ".."))
sys.path.insert(0, HERE)
from check import find, one, parse, schematic_groups  # noqa: E402

EDGE_OK = {"J1": 1.0, "J2": 1.0, "J6": 1.0}
KEEPOUT_ALLOWED = {"ANT1 keepout": {"AE1"}, "AE2 keepout": {"AE2"}}


def rot(x, y, R):
    a = math.radians(R)
    return x * math.cos(a) + y * math.sin(a), -x * math.sin(a) + y * math.cos(a)


def overlap(a, b, eps=1e-3):
    return a[0] < b[2] - eps and b[0] < a[2] - eps and a[1] < b[3] - eps and b[1] < a[3] - eps


def main():
    board = parse(open(os.path.join(OUT, "apollo-mesh-nano.kicad_pcb")).read())
    fails = []

    # ---- outline
    r = [g for g in find(board, "gr_rect") if one(g, "layer")[1] == "Edge.Cuts"][0]
    bx0, by0 = float(one(r, "start")[1]), float(one(r, "start")[2])
    bx1, by1 = float(one(r, "end")[1]), float(one(r, "end")[2])

    # ---- footprints
    fps = []
    for fp in find(board, "footprint"):
        at = one(fp, "at")
        X, Y, R = float(at[1]), float(at[2]), float(at[3]) if len(at) > 3 else 0.0
        side = "top" if one(fp, "layer")[1] == "F.Cu" else "bottom"
        ref = [p[2] for p in find(fp, "property") if p[1] == "Reference"][0]
        crts = {}
        for cs, crt in (("top", "F.CrtYd"), ("bottom", "B.CrtYd")):
            pts = []
            for k in ("fp_line", "fp_rect", "fp_poly", "fp_circle", "fp_arc"):
                for it in find(fp, k):
                    if one(it, "layer")[1] != crt:
                        continue
                    for kk in ("start", "end", "mid", "center"):
                        e = one(it, kk)
                        if e:
                            pts.append((float(e[1]), float(e[2])))
                    pp = one(it, "pts")
                    if pp:
                        pts += [(float(a[1]), float(a[2])) for a in find(pp, "xy")]
            if pts:
                g = [rot(x, y, R) for x, y in pts]
                crts[cs] = (X + min(p[0] for p in g), Y + min(p[1] for p in g), X + max(p[0] for p in g), Y + max(p[1] for p in g))
        if side not in crts:
            fails.append(f"{ref}: no courtyard on its own side")
            continue
        bb = crts[side]
        pads = []
        for p in find(fp, "pad"):
            pat = one(p, "at")
            gx, gy = rot(float(pat[1]), float(pat[2]), R)
            net = one(p, "net")
            dr = one(p, "drill")
            drill = max((float(v) for v in dr[1:] if not isinstance(v, list) and v != "oval"), default=0) if dr else 0
            pads.append((p[1], X + gx, Y + gy, p[2], drill, net[2] if net else None))
        path = one(fp, "path")[1]
        fps.append(dict(ref=ref, side=side, bb=bb, crts=crts, pads=pads, path=path))

    # 1. connectivity
    groups = defaultdict(set)
    for f_ in fps:
        for num, _, _, _, _, net in f_["pads"]:
            if net:
                groups[net].add((f_["ref"], num))
    board_groups = {frozenset(v) for v in groups.values() if len(v) > 1}
    sch_groups = set(schematic_groups())
    singles = [n for n, v in groups.items() if len(v) < 2 and not n.startswith("unconnected-(")]
    if board_groups != sch_groups or singles:
        fails.append(f"connectivity differs: {len(sch_groups - board_groups)} schematic nets missing, "
                     f"{len(board_groups - sch_groups)} extra board nets, single-pad nets {singles}")
    else:
        print(f"PASS connectivity: {len(board_groups)} nets match the schematic pin-for-pin")

    # 2. symbol links
    sym_paths = set()
    sheet_uuid = {}
    root = parse(open(os.path.join(OUT, "apollo-mesh-nano.kicad_sch")).read())
    for s in find(root, "sheet"):
        fn = [p[2] for p in find(s, "property") if p[1] == "Sheetfile"][0]
        sheet_uuid[fn] = one(s, "uuid")[1]
    sym_refs = {}
    for path in glob.glob(os.path.join(OUT, "*.kicad_sch")):
        fn = os.path.basename(path)
        if fn not in sheet_uuid:
            continue
        for inst in find(parse(open(path).read()), "symbol"):
            ref = [p[2] for p in find(inst, "property") if p[1] == "Reference"][0]
            unit = int(one(inst, "unit")[1])
            sym_refs.setdefault(ref, {})[unit] = f"/{sheet_uuid[fn]}/{one(inst, 'uuid')[1]}"
    for ref, units in sym_refs.items():
        sym_paths.add(units[min(units)])
    fp_paths = {f_["path"] for f_ in fps}
    if fp_paths != sym_paths or len(fps) != len(sym_refs):
        fails.append(f"symbol links: {len(sym_paths - fp_paths)} symbols without footprint, {len(fp_paths - sym_paths)} orphan footprints")
    else:
        print(f"PASS symbol links: {len(fps)} footprints <-> {len(sym_refs)} symbols")

    # 3. courtyard overlaps
    n_ov = 0
    for i, a in enumerate(fps):
        for b in fps[i + 1:]:
            for s in ("top", "bottom"):   # a footprint may have courtyard on both sides (the PCB antenna)
                if s in a["crts"] and s in b["crts"] and overlap(a["crts"][s], b["crts"][s]):
                    fails.append(f"courtyard overlap {a['ref']} / {b['ref']} ({s})")
                    n_ov += 1
    if not n_ov:
        print("PASS courtyards: no overlaps on either side")

    # 4. outline
    n_out = 0
    for f_ in fps:
        tol = EDGE_OK.get(f_["ref"], 0.0) + 1e-3
        x0, y0, x1, y1 = f_["bb"]
        if x0 < bx0 - tol or y0 < by0 - tol or x1 > bx1 + tol or y1 > by1 + tol:
            fails.append(f"{f_['ref']} outside the board outline")
            n_out += 1
    if not n_out:
        print(f"PASS outline: all courtyards inside {bx1 - bx0:g} x {by1 - by0:g} mm (edge connectors within allowance)")

    # 5. keepouts
    n_k = 0
    for z in find(board, "zone"):
        name = one(z, "name")[1] if one(z, "name") else ""
        base = name.replace(" inner", "").replace(" outer", "")
        if base not in KEEPOUT_ALLOWED or not name.endswith("inner"):
            continue
        xy = [(float(a[1]), float(a[2])) for a in find(one(one(z, "polygon"), "pts"), "xy")]
        kb = (min(p[0] for p in xy), min(p[1] for p in xy), max(p[0] for p in xy), max(p[1] for p in xy))
        for f_ in fps:
            if f_["ref"] not in KEEPOUT_ALLOWED[base] and overlap(f_["bb"], kb):
                fails.append(f"{f_['ref']} intrudes into {base}")
                n_k += 1
    if not n_k:
        print("PASS keepouts: only the antennas sit in their keepouts")

    # 6. holes vs other side
    n_h = 0
    for f_ in fps:
        for num, x, y, typ, drill, _ in f_["pads"]:
            if typ not in ("thru_hole", "np_thru_hole"):
                continue
            hb = (x - drill / 2, y - drill / 2, x + drill / 2, y + drill / 2)
            for g in fps:
                if g is not f_ and g["side"] != f_["side"] and overlap(hb, g["bb"]):
                    fails.append(f"hole of {f_['ref']} at ({x - bx0:.2f},{y - by0:.2f}) under {g['ref']}")
                    n_h += 1
    if not n_h:
        print("PASS holes: no drilled hole under a part on the other side")

    # 7. stackup
    st = one(one(board, "setup"), "stackup")
    th = sum(float(one(l, "thickness")[1]) for l in find(st, "layer") if one(l, "thickness"))
    cu = [l for l in find(st, "layer") if one(l, "type")[1] == "copper"]
    if len(cu) != 4 or abs(th - 0.8) > 0.05:
        fails.append(f"stackup: {len(cu)} copper layers, {th:.3f} mm")
    else:
        print(f"PASS stackup: 4 copper layers, {th:.3f} mm")

    top = sum(1 for f_ in fps if f_["side"] == "top")
    print(f"{len(fps)} footprints ({top} top, {len(fps) - top} bottom)")
    for msg in fails:
        print("FAIL", msg)
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
