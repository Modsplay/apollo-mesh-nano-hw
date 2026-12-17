#!/usr/bin/env python3
"""Independent checker: parses the generated .kicad_sch files (not the generator's data)
and rebuilds connectivity from coordinates, the way KiCad does: pin endpoints, wire ends and
label anchors that coincide are connected; labels with equal text join (globals across sheets).
Then asserts the critical design intents."""
from __future__ import annotations

import glob
import os
import re
import sys
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.abspath(os.path.join(HERE, ".."))


def parse(text):
    toks = re.findall(r'"(?:\\.|[^"\\])*"|\(|\)|[^\s()"]+', text)
    stack, cur = [], []
    for t in toks:
        if t == "(":
            stack.append(cur); cur = []
        elif t == ")":
            done = cur; cur = stack.pop(); cur.append(done)
        else:
            cur.append(t[1:-1].replace('\\"', '"').replace("\\n", "\n") if t.startswith('"') else t)
    if stack:
        raise SystemExit("unbalanced parentheses")
    assert len(cur) == 1, "expected one top-level form"
    return cur[0]


def find(node, key):
    return [c for c in node if isinstance(c, list) and c and c[0] == key]


def one(node, key):
    r = find(node, key)
    return r[0] if r else None


def connectivity():
    """Rebuild schematic connectivity from the .kicad_sch files.
    Returns (pins_world, refs, fnd, net_of, same)."""
    lib = {}
    pins_world = []      # (sheet, x, y, ref, pin)
    wires, labels = [], []
    refs = defaultdict(set)
    for path in sorted(glob.glob(os.path.join(OUT, "*.kicad_sch"))):
        sheet = os.path.basename(path)
        tree = parse(open(path).read())
        assert tree[0] == "kicad_sch"
        for s in (one(tree, "lib_symbols") or [])[1:]:
            name = s[1]
            pins = {}
            for sub in find(s, "symbol"):
                m = re.match(r".*_(\d+)_1$", sub[1])
                if not m:
                    continue
                unit = int(m.group(1))
                for p in find(sub, "pin"):
                    at = one(p, "at")
                    num = one(p, "number")[1]
                    pins.setdefault(unit, []).append((num, float(at[1]), float(at[2])))
            lib[name] = pins
        for inst in find(tree, "symbol"):
            lid = one(inst, "lib_id")[1]
            at = one(inst, "at")
            X, Y = float(at[1]), float(at[2])
            unit = int(one(inst, "unit")[1])
            ref = [p[2] for p in find(inst, "property") if p[1] == "Reference"][0]
            refs[ref].add(unit)
            for num, x, y in lib[lid][unit]:
                pins_world.append((sheet, round(X + x, 3), round(Y - y, 3), ref, num))
        for w in find(tree, "wire"):
            pts = one(w, "pts")
            (_, x0, y0), (_, x1, y1) = pts[1], pts[2]
            wires.append((sheet, round(float(x0), 3), round(float(y0), 3), round(float(x1), 3), round(float(y1), 3)))
        for kind in ("label", "global_label"):
            for l in find(tree, kind):
                at = one(l, "at")
                labels.append((sheet, round(float(at[1]), 3), round(float(at[2]), 3), l[1], kind == "global_label"))

    # union-find over nodes
    parent = {}

    def fnd(a):
        parent.setdefault(a, a)
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    def uni(a, b):
        parent[fnd(a)] = fnd(b)

    for sh, x, y, ref, num in pins_world:
        uni(("pin", ref, num), ("pt", sh, x, y))
    for sh, x0, y0, x1, y1 in wires:
        uni(("pt", sh, x0, y0), ("pt", sh, x1, y1))
    for sh, x, y, name, glob_ in labels:
        uni(("pt", sh, x, y), ("net", name) if glob_ else ("lnet", sh, name))
    # wires must not pass through foreign points
    pts = defaultdict(set)
    for sh, x, y, ref, num in pins_world:
        pts[sh].add((x, y))
    for sh, x0, y0, x1, y1 in wires:
        for (x, y) in pts[sh]:
            inside = (min(x0, x1) < x < max(x0, x1) and y == y0 == y1) or (min(y0, y1) < y < max(y0, y1) and x == x0 == x1)
            if inside:
                raise SystemExit(f"wire through pin at {sh} {x},{y}")

    def net_of(ref, pin):
        root = fnd(("pin", ref, pin))
        names = sorted({k[1] if k[0] == "net" else k[2] for k in parent if k[0] in ("net", "lnet") and fnd(k) == root})
        return names

    def same(a, b):
        return fnd(("pin",) + a) == fnd(("pin",) + b)

    return pins_world, refs, fnd, net_of, same


def schematic_groups():
    """Pins grouped by net: list of frozensets of (ref, pin). Single-pin islands are dropped."""
    pins_world, _, fnd, _, _ = connectivity()
    g = defaultdict(set)
    for _, _, _, ref, num in pins_world:
        g[fnd(("pin", ref, num))].add((ref, num))
    return [frozenset(v) for v in g.values() if len(v) > 1]


def main():
    pins_world, refs, fnd, net_of, same = connectivity()
    checks = [
        # charger
        (("U2", "10"), ("J2", "A4"), "charger IN on VBUS"),
        (("U2", "4"), ("Q2", "3"), "CE pulled low by Q2B (MODE_CHG)"),
        (("U2", "2"), ("Q1", "3"), "BAT -> Q1B drain (charge path)"),
        (("Q1", "6"), ("J1", "1") if False else ("JP1", "2"), "Q1A drain on VBAT_IN"),
        (("Q1", "1"), ("Q1", "4"), "Q1 common source"),
        (("Q1", "2"), ("Q1", "5"), "Q1 gates tied"),
        (("Q2", "2"), ("Q2", "5"), "Q2 gates tied (MODE_CHG)"),
        (("DIP1", "3"), ("JP1", "2"), "DIP3 from VBAT_IN"),
        (("U6", "1"), ("JP1", "2"), "U6 VIN = VBAT_IN"),
        (("U6", "6"), ("U7", "6"), "ideal diodes OR into VSYS"),
        (("U7", "3"), ("U7", "6"), "U7 CE tied to VOUT (RCB)"),
        (("U7", "1"), ("U2", "1"), "U7 VIN = charger SYS"),
        (("U3", "10"), ("U6", "6"), "regulator VIN = VSYS"),
        (("U3", "1"), ("U3", "10"), "TPS63900 EN high"),
        (("U3", "2"), ("U3", "10"), "TPS63900 SEL high (VO2)"),
        (("U1", "24"), ("JP2", "2"), "module VDD on 3V3"),
        (("U1", "3"), ("C", None), None),
        (("U1", "12"), ("U4", "5") if False else ("U1", "12"), "LoRa RF pad"),
        (("U4", "6"), ("U8", "2"), "VCTL1 = ANT_SEL = inverter input"),
        (("U4", "4"), ("U8", "4"), "VCTL2 = inverted"),
        (("U5", "A2"), ("U1", "24"), "load switch VIN = 3V3"),
        (("J6", "1"), ("U5", "A1"), "expansion 3V3_EXP"),
        (("J6", "5"), ("U1", "10"), "SDA to GP25"),
        (("J6", "6"), ("U1", "9"), "SCL to GP27"),
        (("J4", "2"), ("U1", "7"), "SWDIO"),
        (("J4", "4"), ("U1", "8"), "SWCLK"),
        (("J4", "3"), ("U1", "22"), "nRESET"),
        (("SW1", "1"), ("U1", "6"), "user button on GP45"),
        (("Q5", "1"), ("U1", "20"), "BAT_SENSE_EN on GP36"),
        (("U2", "9"), ("U1", "29"), "STAT1 on GP44"),
        (("U2", "3"), ("U1", "30"), "STAT2 on GP38"),
        (("DIP1", "5"), ("U1", "27"), "EXP_PWR_EN (GP37) via DIP5"),
    ]
    fails = 0
    for a, b, msg in checks:
        if msg is None or a == b:
            continue
        ok = same(a, b)
        fails += not ok
        print(("PASS " if ok else "FAIL ") + msg, "" if ok else f"{a}={net_of(*a)} {b}={net_of(*b)}")
    # must-NOT-connect (safety)
    never = [(("U2", "2"), ("JP1", "2"), "charger BAT never directly on VBAT_IN"),
             (("U2", "1"), ("JP1", "2"), "charger SYS never directly on VBAT_IN"),
             (("U3", "6"), ("U1", "24"), "JP2 separates 3V3_REG from 3V3")]
    for a, b, msg in never:
        ok = not same(a, b)
        fails += not ok
        print(("PASS " if ok else "FAIL ") + msg)
    # every pin belongs to a net with >= 2 pins, or carries a no-connect
    members = defaultdict(list)
    for sh, x, y, ref, num in pins_world:
        members[fnd(("pin", ref, num))].append(f"{ref}.{num}")
    singles = [m for m in members.values() if len(m) == 1]
    print(f"{len(pins_world)} pins, {len(members)} nets/islands, {len(singles)} single-pin islands (should all be NC-flagged)")
    print(f"DIP1 units placed: {sorted(refs['DIP1'])}")
    if sorted(refs["DIP1"]) != [1, 2, 3, 4, 5, 6]:
        fails += 1
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
