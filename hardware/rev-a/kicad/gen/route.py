#!/usr/bin/env python3
"""Route the Apollo Mesh Nano Rev A board: python3 route.py  (after pcb.py).

A gridded A* router, with rip-up and reroute, for the placed board that pcb.py writes:
  * Geometry comes from KiCad itself (pcbnew): exact pad polygons, holes, keepouts. The script
    re-runs itself in the KiCad Flatpak's Python when `pcbnew` isn't importable.
  * Signals use F.Cu and B.Cu, plus In2.Cu (the 3V3 plane, at a cost) where they run out of room.
    In1 (GND) stays an unbroken plane: the RF reference.
  * GND and 3V3 pads each get a short stub and a via to their plane ("fanout").
  * RF nets are routed first, on F.Cu only (over the In1 GND reference), with no vias.
  * Clearances are exact at grid points: every point a track centre passes through keeps
    (clearance + half width) from foreign copper, measured on a signed-distance field. The 50 um grid
    and a 10 um margin cover the chord between neighbouring points.
  * Each net class tries its normal width first and falls back to narrower ones (neck-down at fine-pitch pads).
Writes segments and vias into apollo-mesh-nano.kicad_pcb (KiCad 8 syntax) and routes.json. Zones
are left unfilled: run DRC with --refill-zones, or press B in KiCad.
"""
import ctypes
import fnmatch
import json
import math
import os
import re
import subprocess
import sys
import time
import uuid

HERE = os.path.dirname(os.path.abspath(__file__))
KDIR = os.path.dirname(HERE)
BOARD = os.path.join(KDIR, "apollo-mesh-nano.kicad_pcb")

try:
    import numpy as np
    import pcbnew
except ImportError:
    os.execvp("flatpak", ["flatpak", "run", f"--filesystem={KDIR}", "--command=python3", "org.kicad.KiCad",
                          os.path.abspath(__file__), *sys.argv[1:]])

sys.path.insert(0, HERE)
from gen import NETCLASS_PATTERNS  # noqa: E402

# ----------------------------------------------------------------------------- rules (mm)
G = 0.05                      # grid pitch
def _outline(path):
    """Board origin and size from the Edge.Cuts rectangle pcb.py writes."""
    m = re.search(r'\(gr_rect \(start ([\d.]+) ([\d.]+)\) \(end ([\d.]+) ([\d.]+)\)[^\n]*Edge\.Cuts', open(path).read())
    x0, y0, x1, y1 = map(float, m.groups())
    return x0, y0, x1 - x0, y1 - y0


OX, OY, BW, BH = _outline(BOARD)
NX, NY = int(round(BW / G)) + 1, int(round(BH / G)) + 1
N = NX * NY
MARGIN = 0.005
EDGE = 0.25                   # copper to board edge
HOLE_CL = 0.25                # hole to foreign copper (board rule file)
HOLE_HOLE = 0.25
CLEAR = {"Default": 0.15, "Power": 0.15, "RF": 0.2}
WIDTHS = {"Default": [0.15, 0.12, 0.1], "Power": [0.3, 0.2, 0.15, 0.12], "RF": [0.3, 0.2, 0.15, 0.12]}
# RF tracks are routed at up to 0.3 mm (the path search keeps that much room), then written at most
# RF_TRACK wide: 50-ohm GCPW on the placeholder stackup (tools/gcpw.py). Narrowing only adds clearance.
RF_TRACK = 0.2
VIA = (0.45, 0.2)             # diameter, drill (the Power class's 0.6/0.3 is not needed on this board)
PLANES = {"GND"}              # net carried by the solid In1 plane: its pads fan out to a via.
                              # 3V3 is routed as a net; the In2 3V3 pour (cut by In2 tracks) only adds copper.
VIA_COST = 14                 # in grid steps (0.7 mm)
TURN = 0.4                    # per 45 degree turn
EP_AREA = 0.8                 # own-net pads larger than this (mm^2) may hold a via (exposed pads)
PAD = int(math.ceil((max(CLEAR.values()) + max(max(w) for w in WIDTHS.values()) / 2 + VIA[0] / 2 + 0.3) / G)) + 2
F, B, I2 = 0, 1, 2           # routing layers; In2 (the 3V3 plane) carries tracks where the outer layers run out
NL = 3
ALL = (F, B, I2)
LAYER_NAMES = ("F.Cu", "B.Cu", "In2.Cu")
LAYER_COST = np.array([0.0, 0.0, 0.6], np.float32)   # extra cost per step: keep In2 mostly plane
POWER_LCOST = np.array([0.0, 0.0, 3.0], np.float32)  # power nets: In2 only where nothing else fits
KL = None  # pcbnew layer ids, filled in once pcbnew is loaded


def netclass(name):
    for nc in NETCLASS_PATTERNS:
        p = nc["pattern"]
        if fnmatch.fnmatchcase(name, p) or fnmatch.fnmatchcase(name, "*/" + p.lstrip("*")):
            return nc["netclass"]
    return "Default"


def mm(v):
    return v / 1e6


# ----------------------------------------------------------------------------- distance fields
class Obj:
    """A piece of geometry with a signed-distance field over a grid window.
    kind: copper | hole | keep_track | keep_via; net: name ('' = no net, None = blocks everyone)."""
    __slots__ = ("kind", "net", "layers", "cl", "j0", "i0", "sd", "pad", "area", "tag", "geom")

    def __init__(self, kind, net, layers, cl, window, sd, pad=False, area=0.0, tag=None, geom=None):
        self.kind, self.net, self.layers, self.cl = kind, net, layers, cl
        (self.j0, self.i0), self.sd = window, sd
        self.pad, self.area, self.tag, self.geom = pad, area, tag, geom


def window(xmin, ymin, xmax, ymax):
    i0 = max(0, int(math.floor((xmin - OX) / G)) - PAD)
    i1 = min(NX - 1, int(math.ceil((xmax - OX) / G)) + PAD)
    j0 = max(0, int(math.floor((ymin - OY) / G)) - PAD)
    j1 = min(NY - 1, int(math.ceil((ymax - OY) / G)) + PAD)
    xs = OX + np.arange(i0, i1 + 1) * G
    ys = OY + np.arange(j0, j1 + 1) * G
    PX, PY = np.meshgrid(xs, ys)
    return (j0, i0), PX, PY


def seg_dist(PX, PY, ax, ay, bx, by):
    dx, dy = bx - ax, by - ay
    L2 = dx * dx + dy * dy
    if L2 == 0:
        return np.hypot(PX - ax, PY - ay)
    t = np.clip(((PX - ax) * dx + (PY - ay) * dy) / L2, 0, 1)
    return np.hypot(PX - (ax + t * dx), PY - (ay + t * dy))


def sd_polygon(pts):
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    win, PX, PY = window(min(xs), min(ys), max(xs), max(ys))
    d = np.full(PX.shape, np.inf)
    inside = np.zeros(PX.shape, bool)
    n = len(pts)
    for k in range(n):
        (ax, ay), (bx, by) = pts[k], pts[(k + 1) % n]
        d = np.minimum(d, seg_dist(PX, PY, ax, ay, bx, by))
        if ay != by:
            cond = (ay > PY) != (by > PY)
            xint = ax + (PY - ay) * (bx - ax) / (by - ay)
            inside ^= cond & (PX < xint)
    return win, np.where(inside, -d, d).astype(np.float32)


def sd_capsule(ax, ay, bx, by, r):
    win, PX, PY = window(min(ax, bx) - r, min(ay, by) - r, max(ax, bx) + r, max(ay, by) + r)
    return win, (seg_dist(PX, PY, ax, ay, bx, by) - r).astype(np.float32)


def poly_area(pts):
    return abs(sum(pts[k][0] * pts[k - 1][1] - pts[k - 1][0] * pts[k][1] for k in range(len(pts)))) / 2


# ----------------------------------------------------------------------------- board
class Board:
    def __init__(self, path):
        self.kb = pcbnew.LoadBoard(path)
        self.fixed = []                 # Obj
        self.pads = []                  # dict(ref, num, net, layers, objs)
        self.routed = {}                # net -> list of (Obj..., record)
        self.load()

    def load(self):
        kb = self.kb
        for fp in kb.GetFootprints():
            ref = fp.GetReference()
            for p in fp.Pads():
                net = p.GetNetname()
                cl = CLEAR[netclass(net)] if net else 0.15
                layers = [L for L in ALL if p.IsOnLayer(KL[L])]
                rec = dict(ref=ref, num=p.GetNumber(), net=net, layers=set(layers), objs=[],
                           tht=p.GetAttribute() == pcbnew.PAD_ATTRIB_PTH)
                for L in layers:
                    kl = KL[L]
                    ps = p.GetEffectivePolygon(kl, pcbnew.ERROR_INSIDE)
                    for o in range(ps.OutlineCount()):
                        ol = ps.COutline(o)
                        pts = [(mm(ol.CPoint(k).x), mm(ol.CPoint(k).y)) for k in range(ol.PointCount())]
                        win, sd = sd_polygon(pts)
                        ob = Obj("copper", net, {L}, cl, win, sd, pad=True, area=poly_area(pts), tag=(ref, p.GetNumber()))
                        rec["objs"].append(ob)
                        self.fixed.append(ob)
                if p.HasHole():
                    pos = p.GetPosition()
                    sx, sy = mm(p.GetDrillSizeX()), mm(p.GetDrillSizeY())
                    x, y = mm(pos.x), mm(pos.y)
                    r = min(sx, sy) / 2
                    ang = math.radians(p.GetOrientation().AsDegrees())
                    half = (max(sx, sy) - min(sx, sy)) / 2
                    if sx >= sy:
                        dx, dy = half * math.cos(ang), -half * math.sin(ang)
                    else:
                        dx, dy = half * math.sin(ang), half * math.cos(ang)
                    win, sd = sd_capsule(x - dx, y - dy, x + dx, y + dy, r)
                    npth = p.GetAttribute() == pcbnew.PAD_ATTRIB_NPTH
                    self.fixed.append(Obj("hole", None if npth else net, set(ALL), HOLE_CL, win, sd, geom=(x, y, r)))
                self.pads.append(rec)
            for item in fp.GraphicalItems():     # e.g. a solder jumper's bridge: keep clear of its box
                for L, kl in ((F, pcbnew.F_Cu), (B, pcbnew.B_Cu)):
                    if item.IsOnLayer(kl):
                        bb = item.GetBoundingBox()
                        x0, y0, x1, y1 = mm(bb.GetLeft()), mm(bb.GetTop()), mm(bb.GetRight()), mm(bb.GetBottom())
                        win, sd = sd_polygon([(x0, y0), (x1, y0), (x1, y1), (x0, y1)])
                        self.fixed.append(Obj("copper", None, {L}, 0.15, win, sd))
            for z in fp.Zones():
                self.add_rule_area(z)
        for z in kb.Zones():
            self.add_rule_area(z)

    def add_rule_area(self, z):
        if not z.GetIsRuleArea():
            return
        ol = z.Outline().COutline(0)
        pts = [(mm(ol.CPoint(k).x), mm(ol.CPoint(k).y)) for k in range(ol.PointCount())]
        win, sd = sd_polygon(pts)
        on = {L for L in ALL if z.IsOnLayer(KL[L])}
        if z.GetDoNotAllowTracks() and on:
            self.fixed.append(Obj("keep_track", None, on, 0, win, sd))
        if z.GetDoNotAllowVias():
            self.fixed.append(Obj("keep_via", None, set(ALL), 0, win, sd))


# ----------------------------------------------------------------------------- maps
_edge_cache = {}


def edge_mask(dist):
    if dist not in _edge_cache:
        xs = np.arange(NX) * G
        ys = np.arange(NY) * G
        dx = np.minimum(xs, BW - xs)
        dy = np.minimum(ys, BH - ys)
        _edge_cache[dist] = np.minimum.outer(dy, dx) < dist
    return _edge_cache[dist]


def track_block(objs, net, cls, w, layer, edge=True):
    """Grid points where a track centre of `net` (class cls, width w) may not go on `layer`."""
    m = edge_mask(EDGE + w / 2 + MARGIN).copy() if edge else np.zeros((NY, NX), bool)
    h = w / 2 + MARGIN
    for o in objs:
        if layer not in o.layers:
            continue
        if o.kind == "copper":
            if o.net == net and net:
                continue
            thr = max(CLEAR[cls], o.cl) + h
        elif o.kind == "hole":
            if o.net == net and net:
                continue
            thr = HOLE_CL + h
        elif o.kind == "keep_track":
            thr = h
        else:
            continue
        hgt, wid = o.sd.shape
        m[o.j0:o.j0 + hgt, o.i0:o.i0 + wid] |= o.sd < thr
    return m


def via_block(objs, net, cls, edge=True):
    vd, vh = VIA
    m = edge_mask(EDGE + vd / 2 + MARGIN).copy() if edge else np.zeros((NY, NX), bool)
    for o in objs:
        hgt, wid = o.sd.shape
        win = m[o.j0:o.j0 + hgt, o.i0:o.i0 + wid]
        if o.kind == "copper":
            if o.net == net and net:
                if o.pad and o.area < EP_AREA:
                    win |= o.sd < vd / 2 + 0.05          # no via in a small pad
                continue
            win |= o.sd < max(CLEAR[cls], o.cl) + vd / 2 + MARGIN
            if o.pad:
                win |= o.sd < vd / 2 + 0.05
        elif o.kind == "hole":
            win |= o.sd < HOLE_HOLE + vh / 2 + MARGIN
            if not (o.net == net and net):
                win |= o.sd < HOLE_CL + vd / 2 + MARGIN
        elif o.kind == "keep_via":
            win |= o.sd < vd / 2 + MARGIN
    return m


def inside_cells(o, shrink=0.005):
    js, is_ = np.nonzero(o.sd <= -shrink)
    return [(o.j0 + j) * NX + (o.i0 + i) for j, i in zip(js, is_)]


# ----------------------------------------------------------------------------- A* (C core)
DIRS = [(1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0), (-1, -1), (0, -1), (1, -1)]
_LIB = None


def clib():
    """astar.c, compiled on first use (gcc is in the KiCad Flatpak runtime)."""
    global _LIB
    if _LIB is None:
        src, so = os.path.join(HERE, "astar.c"), os.path.join(HERE, "astar.so")
        if not os.path.exists(so) or os.path.getmtime(so) < os.path.getmtime(src):
            subprocess.check_call(["gcc", "-O2", "-shared", "-fPIC", "-o", so, src])
        lib = ctypes.CDLL(so)
        P = ctypes.c_void_p
        lib.astar.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.c_int, P, P, P, P, P, P, P, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                              ctypes.c_float, ctypes.c_float, ctypes.c_float, ctypes.c_int, ctypes.c_int,
                              ctypes.c_int, ctypes.c_int, ctypes.c_int, P, ctypes.c_int]
        lib.astar.restype = ctypes.c_int
        _LIB = lib
    return _LIB


def astar(src, tgt, tblk, vblk, layers, allow_via, tbox, cost=None, via_target=False, max_exp=4_000_000, vcost=None,
          lcost=None):
    """src/tgt: uint8[2N] flags. tblk: uint8[2N]. vblk: uint8[N]. cost: float32[2N] or None.
    Returns the list of states from a source to a goal, or None."""
    out = np.zeros(300_000, np.int32)
    mask = sum(1 << L for L in layers)
    p = lambda a: None if a is None else a.ctypes.data  # noqa: E731
    n = clib().astar(NX, NY, NL, p(LAYER_COST if lcost is None else lcost), p(tblk), p(vblk), p(cost), p(vcost), p(src), p(tgt), int(via_target), int(allow_via), mask,
                     VIA_COST, TURN, 1.2, *tbox, max_exp, p(out), len(out))
    return [int(s) for s in out[:n]] if n > 0 else None


def flags(states):
    a = np.zeros(NL * N, np.uint8)
    if states:
        a[np.fromiter(states, np.int64)] = 1
    return a


def xy(c):
    return OX + (c % NX) * G, OY + (c // NX) * G


def path_to_copper(path):
    """Grid path -> (segments [(layer, x1, y1, x2, y2)], vias [(x, y)])."""
    segs, vias = [], []
    run = [path[0]]

    def flush(run):
        L = run[0] // N
        pts = [s % N for s in run]
        keep = [pts[0]]
        for a, b, c in zip(pts, pts[1:], pts[2:]):
            if (b - a) != (c - b):
                keep.append(b)
        if len(pts) > 1:
            keep.append(pts[-1])
        for a, b in zip(keep, keep[1:]):
            segs.append((L,) + xy(a) + xy(b))

    for s in path[1:]:
        if s // N != run[-1] // N:
            flush(run)
            vias.append(xy(s % N))
            run = [s]
        else:
            run.append(s)
    flush(run)
    return segs, vias


# ----------------------------------------------------------------------------- router
def net_layers(n):
    """RF stays on F.Cu over the In1 ground; everything else may use F.Cu, B.Cu and In2."""
    cls = netclass(n)
    if cls == "RF":
        return {F}
    return set(ALL)


def net_lcost(n):
    """Per-step layer costs: power nets use In2 only where nothing else fits (it's 1 oz in the stackup,
    so a 0.15 mm track there carries ~0.3 A at 10 C rise, above the ~275 mA burst from 2xAA)."""
    return POWER_LCOST if netclass(n) == "Power" and n != "3V3" else LAYER_COST


def fixed_net(n):
    """Nets the rip-up never removes: RF (routed first, short, hand-shaped) and the plane fanouts."""
    return n in PLANES or netclass(n) == "RF"


class Router:
    def __init__(self, bd):
        self.bd = bd
        self.routes = {}        # net -> list of conn records {segs, vias, objs, width}
        self.fail = []
        nets = {}
        for p in bd.pads:
            if p["net"]:
                nets.setdefault(p["net"], []).append(p)
        self.nets = {n: ps for n, ps in nets.items() if len(ps) > 1 or n in PLANES}
        self.hist = {}          # net -> times ripped (negotiated cost)

    def add_conn(self, net, cls, w, segs, vias):
        objs = []
        for L, x1, y1, x2, y2 in segs:
            win, sd = sd_capsule(x1, y1, x2, y2, w / 2)
            objs.append(Obj("copper", net, {L}, CLEAR[cls], win, sd))
        for x, y in vias:
            win, sd = sd_capsule(x, y, x, y, VIA[0] / 2)
            objs.append(Obj("copper", net, set(ALL), CLEAR[cls], win, sd))
            win, sd = sd_capsule(x, y, x, y, VIA[1] / 2)
            objs.append(Obj("hole", net, set(ALL), HOLE_CL, win, sd))
        self.routes.setdefault(net, []).append(dict(segs=segs, vias=vias, objs=objs, width=w))

    def objs_of(self, nets):
        return [o for n in nets for c in self.routes.get(n, []) for o in c["objs"]]

    # groups of pads already joined by copper (overlapping pads, e.g. the antenna's helix)
    def groups(self, net):
        pads = self.nets[net]
        parent = list(range(len(pads)))

        def find(a):
            while parent[a] != a:
                parent[a] = parent[parent[a]]
                a = parent[a]
            return a
        cells = []
        for p in pads:
            st = set()
            for o in p["objs"]:
                for c in inside_cells(o, 0.0):
                    for L in o.layers:
                        st.add(L * N + c)
            cells.append(st)
        for a in range(len(pads)):
            for b in range(a + 1, len(pads)):
                if pads[a]["ref"] == pads[b]["ref"] and cells[a] & cells[b]:
                    parent[find(a)] = find(b)
        out = {}
        for k, p in enumerate(pads):
            out.setdefault(find(k), []).append(k)
        return [[pads[k] for k in v] for v in out.values()]

    def pad_states(self, plist, layers):
        st = set()
        for p in plist:
            for o in p["objs"]:
                L = next(iter(o.layers))
                if L in layers:
                    st |= {L * N + c for c in inside_cells(o)}
        return st

    def tree_states(self, net, groups_done, layers):
        st = set()
        for grp in groups_done:
            st |= self.pad_states(grp, layers)
        for c in self.routes.get(net, []):
            for L, x1, y1, x2, y2 in c["segs"]:
                if L in layers:
                    st |= {L * N + cc for cc in line_cells(x1, y1, x2, y2)}
            for x, y in c["vias"]:
                cc = cell(x, y)
                st |= {L * N + cc for L in layers}
        return st

    def maps(self, net, cls, w, layers, soft):
        """Blocked maps for one connection. With soft, routed copper of nets that may be ripped is a cost
        instead of a wall (higher for nets ripped often), and per-net masks are returned to find blockers."""
        hard_nets = [n for n in self.routes if n != net and (fixed_net(n) or not soft)]
        own_holes = [o for o in self.objs_of([net]) if o.kind == "hole"]   # vias of this net still need drill spacing
        objs_h = self.bd.fixed + self.objs_of(hard_nets) + own_holes
        tb = np.ones(NL * N, np.uint8)
        for L in layers:
            tb[L * N:(L + 1) * N] = track_block(objs_h, net, cls, w, L).ravel()
        vb = via_block(objs_h, net, cls).ravel().astype(np.uint8)
        if not soft:
            return tb, vb, None, None
        cost = np.zeros(NL * N, np.float32)
        per = {}
        noedge = ~edge_mask(EDGE + w / 2 + MARGIN)
        noedge_v = ~edge_mask(EDGE + VIA[0] / 2 + MARGIN)
        for n in self.routes:
            if n == net or fixed_net(n):
                continue
            objs = self.objs_of([n])
            tm = np.zeros(NL * N, bool)
            for L in layers:
                tm[L * N:(L + 1) * N] = (track_block(objs, net, cls, w, L) & noedge).ravel()
            vm = (via_block(objs, net, cls) & noedge_v).ravel()
            pen = 25.0 * (1 + 2 * self.hist.get(n, 0))
            cost += tm * np.float32(pen)
            per[n] = (tm, vm, pen)
        # a via may stand on soft cells; its cost is added through the track cost of the landing cells
        return tb, vb, cost, per

    def connect(self, net, cls, layers, allow_via, src, tgt_states, soft):
        """Route one connection; returns path or None (hard), or (path, blockers) with soft."""
        widths = WIDTHS[cls] if not soft else WIDTHS[cls][-1:]
        for w in widths:
            tb, vb, cost, per = self.maps(net, cls, w, layers, soft)
            tgt = flags(tgt_states)
            path = astar(flags(src), tgt, tb, vb, layers, allow_via, bbox_states(tgt_states), cost=cost,
                         lcost=net_lcost(net))
            if path:
                if soft:
                    hits = set()
                    pts = np.array(path, np.int64)
                    vias = np.array([b % N for a, b in zip(path, path[1:]) if a // N != b // N] or [0], np.int64)
                    for n, (tm, vm, pen) in per.items():
                        if tm[pts].any() or (len(vias) and vm[vias].any() and len(path) > 1
                                             and any(a // N != b // N for a, b in zip(path, path[1:]))):
                            hits.add(n)
                    return path, w, hits
                return path, w, None
        return None

    def route_net(self, net, soft=False):
        """Hard: returns None on success, or 'fail'. Soft: returns the set of nets blocking the first
        connection that fails (None when even that fails)."""
        cls = netclass(net)
        layers = net_layers(net)
        allow_via = cls != "RF"
        grps = self.groups(net)
        if len(grps) < 2:
            return None

        def centre(g):
            pts = [(o.i0 + o.sd.shape[1] / 2, o.j0 + o.sd.shape[0] / 2) for p in g for o in p["objs"]]
            return sum(a for a, _ in pts) / len(pts), sum(b for _, b in pts) / len(pts)
        grps.sort(key=lambda g: -sum(len(p["objs"]) for p in g))
        done = [grps.pop(0)]
        while grps:
            dc = [centre(g) for g in done]
            grps.sort(key=lambda g: min(math.dist(centre(g), d) for d in dc))
            g = grps.pop(0)
            src = self.pad_states(g, layers)
            tgt = self.tree_states(net, done, layers)
            if not src or not tgt:
                return "fail" if not soft else None
            r = self.connect(net, cls, layers, allow_via, src, tgt, False)
            if r is None:
                if not soft:
                    return "fail"
                r = self.connect(net, cls, layers, allow_via, src, tgt, True)
                return r[2] if r else None
            path, w, _ = r
            self.add_conn(net, cls, w, *path_to_copper(path))
            done.append(g)
        return None

    def fanout(self, net):
        """Every pad group of a plane net gets a via (a plated hole reaches the plane by itself)."""
        cls = netclass(net)
        failed = []
        for grp in self.groups(net):
            if any(p["tht"] for p in grp):
                continue
            layers = {next(iter(o.layers)) for p in grp for o in p["objs"]}
            src = self.pad_states(grp, layers)
            ok = False
            for w in WIDTHS[cls]:
                tb, vb, _, _ = self.maps(net, cls, w, layers, False)
                own = {L * N + cell(x, y) for c in self.routes.get(net, []) for x, y in c["vias"] for L in layers}
                path = astar(flags(src), flags(own), tb, vb, layers, False, (0, 0, NX, NY),
                             via_target=True, max_exp=300_000)
                if path:
                    segs, vias = path_to_copper(path) if len(path) > 1 else ([], [])
                    new = [] if path[-1] in own else [xy(path[-1] % N)]
                    self.add_conn(net, cls, w, segs, vias + new)
                    ok = True
                    break
            if not ok:
                # no room for a via: join any copper of the same net on this layer instead
                tgt = set()
                for g2 in self.groups(net):
                    if g2 is not grp and g2[0] is not grp[0]:
                        tgt |= self.pad_states(g2, layers)
                for c in self.routes.get(net, []):
                    for x, y in c["vias"]:
                        tgt |= {L * N + cell(x, y) for L in layers}
                r = self.connect(net, cls, layers, False, src, tgt, False) if tgt else None
                if r:
                    path, w, _ = r
                    self.add_conn(net, cls, w, *path_to_copper(path))
                else:
                    failed.append(grp[0]["ref"] + "." + grp[0]["num"])
        return failed

    # ------------------------------------------------------------------ negotiated congestion
    NEG_W = {"Default": 0.15, "Power": 0.15}  # one width while negotiating; power is widened afterwards
    MASK_HW = 0.075                            # occupancy masks assume a track of half width <= this

    def hard_maps(self, net, cls, w):
        key = (net, w)
        if key not in self._hard:
            objs = self.bd.fixed + self.objs_of([n for n in self.routes if fixed_net(n)])
            tb = np.ones(NL * N, np.uint8)
            for L in ALL:
                tb[L * N:(L + 1) * N] = track_block(objs, net, cls, w, L).ravel()
            self._hard[key] = (tb, via_block(objs, net, cls).ravel().astype(np.uint8))
        return self._hard[key]

    def occ_of(self, net):
        """(track-centre cells, via cells) that this net's copper denies to every other net."""
        objs = self.objs_of([net])
        tm = np.zeros(NL * N, bool)
        for L in ALL:
            tm[L * N:(L + 1) * N] = track_block(objs, None, "Default", 2 * self.MASK_HW, L, edge=False).ravel()
        vm = via_block(objs, None, "Default", edge=False).ravel()
        return np.flatnonzero(tm), np.flatnonzero(vm)

    def route_neg(self, net, pres):
        cls = netclass(net)
        w = self.NEG_W[cls]
        tb, vb0 = self.hard_maps(net, cls, w)
        h, hv = self.ht, self.hv
        cost = (h + pres * self.Ot * (1 + h)).astype(np.float32)
        vcost = (4 * (hv + pres * self.Ov * (1 + hv))).astype(np.float32)
        layers = net_layers(net)
        grps = self.groups(net)
        if len(grps) < 2:
            return [], []

        def centre(g):
            pts = [(o.i0 + o.sd.shape[1] / 2, o.j0 + o.sd.shape[0] / 2) for p in g for o in p["objs"]]
            return sum(a for a, _ in pts) / len(pts), sum(b for _, b in pts) / len(pts)
        grps.sort(key=lambda g: -sum(len(p["objs"]) for p in g))
        done = [grps.pop(0)]
        states, vias = [], []
        while grps:
            dc = [centre(g) for g in done]
            grps.sort(key=lambda g: min(math.dist(centre(g), d) for d in dc))
            g = grps.pop(0)
            src, tgt = self.pad_states(g, layers), self.tree_states(net, done, layers)
            holes = [o for o in self.objs_of([net]) if o.kind == "hole"]
            vb = vb0 | via_block(holes, net, cls, edge=False).ravel().astype(np.uint8) if holes else vb0
            path = astar(flags(src), flags(tgt), tb, vb, layers, True, bbox_states(tgt), cost=cost, vcost=vcost,
                         lcost=net_lcost(net))
            if not path:
                return None
            segs, vv = path_to_copper(path)
            self.add_conn(net, cls, w, segs, vv)
            states += path
            vias += [b % N for a, b in zip(path, path[1:]) if a // N != b // N]
            done.append(g)
        return states, vias

    def negotiate(self, nets, budget_s, t0, max_iter=160):
        self.Ot = np.zeros(NL * N, np.float32)
        self.Ov = np.zeros(N, np.float32)
        self.ht = np.zeros(NL * N, np.float32)
        self.hv = np.zeros(N, np.float32)
        self._hard = {}
        contrib, used = {}, {}
        todo = list(nets)
        best = None
        for it in range(max_iter):
            pres = min(0.5 * 1.25 ** it, 500.0)
            for net in todo:
                if net in contrib:
                    ti, vi = contrib.pop(net)
                    self.Ot[ti] -= 1
                    self.Ov[vi] -= 1
                self.routes.pop(net, None)
                r = self.route_neg(net, pres)
                if r is None:
                    self.routes.pop(net, None)
                    used[net] = None
                    continue
                used[net] = r
                ti, vi = contrib[net] = self.occ_of(net)
                self.Ot[ti] += 1
                self.Ov[vi] += 1
            # who still overlaps someone else?
            bad, over = [], 0
            for net, r in used.items():
                if r is None:
                    bad.append(net)
                    continue
                st, vv = r
                ti, vi = contrib[net]
                own_t = np.zeros(NL * N, np.float32)
                own_t[ti] = 1
                own_v = np.zeros(N, np.float32)
                own_v[vi] = 1
                st = np.array(st, np.int64)
                ot = st[(self.Ot[st] - own_t[st]) > 0]
                vv = np.array(vv, np.int64)
                ov = vv[(self.Ov[vv] - own_v[vv]) > 0] if len(vv) else vv
                if len(ot) or len(ov):
                    bad.append(net)
                    over += len(ot) + len(ov)
                    self.ht[ot] += 1
                    self.hv[ov] += 1
            unr = [n for n in bad if used[n] is None]
            print(f"  negotiate {it:2d}: pres {pres:8.1f}  {len(bad):2d} nets in conflict "
                  f"({over} points, {len(unr)} unroutable)  {time.time() - t0:6.1f}s"
                  + (f"  {bad}" if len(bad) <= 4 else ""), flush=True)
            if best is None or len(bad) < best[0]:
                best = (len(bad), {n: list(self.routes.get(n, [])) for n in nets}, list(bad))
            if not bad or time.time() - t0 > budget_s:
                break
            todo = [n for n in nets if n in bad] + [n for n in nets if n not in bad and it % 2 == 1]
        # keep the best iteration seen
        for n in nets:
            self.routes.pop(n, None)
            if best[1][n]:
                self.routes[n] = best[1][n]
        return best[2]

    def run(self, budget_s=3600):
        def order_key(n):
            xs = [o.i0 + o.sd.shape[1] / 2 for p in self.nets[n] for o in p["objs"]]
            ys = [o.j0 + o.sd.shape[0] / 2 for p in self.nets[n] for o in p["objs"]]
            return ({"RF": 0, "Power": 2, "Default": 3}[netclass(n)], (max(xs) - min(xs)) + (max(ys) - min(ys)))
        t0 = time.time()
        signal = sorted((n for n in self.nets if n not in PLANES), key=order_key)
        for net in [n for n in signal if netclass(n) == "RF"]:
            if self.route_net(net):
                self.fail.append((net, "RF unroutable"))
            print(f"  RF     {net:28s} {time.time() - t0:6.1f}s", flush=True)
        for net in sorted(PLANES & set(self.nets)):
            bad = self.fanout(net)
            print(f"  fanout {net:28s} {time.time() - t0:6.1f}s  {('unconnected: ' + str(bad)) if bad else ''}", flush=True)
            if bad:
                self.fail.append((net, bad))
        rest = [n for n in signal if netclass(n) != "RF"]
        bad = self.negotiate(rest, budget_s, t0)
        # repair: whatever still overlaps is re-routed exactly against everything else, with rip-up
        bad = self.repair(bad, rest, t0)
        for n in bad:
            self.fail.append((n, "conflict"))
        self.widen([n for n in rest if netclass(n) == "Power" and n not in bad], t0)
        return self.fail

    def legal(self, net):
        """True if this net's copper keeps exact clearance to everything else."""
        cls = netclass(net)
        others = self.bd.fixed + self.objs_of([n for n in self.routes if n != net])
        for c in self.routes.get(net, []):
            w = c["width"]
            for L, x1, y1, x2, y2 in c["segs"]:
                m = track_block(others, net, cls, w, L)
                if any(m.ravel()[cc] for cc in line_cells(x1, y1, x2, y2)):
                    return False
            if c["vias"]:
                vm = via_block(others, net, cls).ravel()
                if any(vm[cell(x, y)] for x, y in c["vias"]):
                    return False
        return True

    def repair(self, bad, nets, t0, rounds=60):
        bad = [n for n in nets if n in bad or not self.legal(n)]
        snapshot = {n: list(c) for n, c in self.routes.items()}
        before = len(bad)
        print(f"  repair: {len(bad)} nets to fix exactly: {bad}", flush=True)
        queue, tries = list(bad), {}
        while queue and sum(tries.values()) < rounds:
            net = queue.pop(0)
            tries[net] = tries.get(net, 0) + 1
            self.routes.pop(net, None)
            if self.route_net(net) is None:
                print(f"  repaired {net}", flush=True)
                continue
            self.routes.pop(net, None)
            hits = self.route_net(net, soft=True)
            self.routes.pop(net, None)
            if not hits:
                queue.append(net)
                continue
            for n in hits:
                self.hist[n] = self.hist.get(n, 0) + 1
                self.routes.pop(n, None)
            if self.route_net(net) is not None:
                self.routes.pop(net, None)
                queue.append(net)
            else:
                print(f"  repaired {net} (ripped {sorted(hits)})", flush=True)
            queue += [n for n in hits if n not in queue]
        left = [n for n in nets if n not in self.routes or not self.legal(n)]
        if len(left) > before:      # never leave the board worse than negotiation did
            self.routes = snapshot
            left = [n for n in nets if n not in self.routes or not self.legal(n)]
            print(f"  repair made it worse; kept the negotiated result", flush=True)
        print(f"  repair done: {len(left)} left {left}  {time.time() - t0:.0f}s", flush=True)
        return left

    def widen(self, nets, t0):
        """Re-route power nets at their full width where the board has room; keep 0.15 mm otherwise."""
        def area(conns):     # width x length: more copper is better
            return sum(c["width"] * math.dist((x1, y1), (x2, y2)) for c in conns for _, x1, y1, x2, y2 in c["segs"])
        for net in nets:
            old = self.routes.pop(net, None)
            if self.route_net(net) is None and area(self.routes.get(net, [])) > area(old) * 1.05:
                print(f"  widened {net} to {sorted({c['width'] for c in self.routes[net]})}", flush=True)
            else:
                self.routes[net] = old
        print(f"  widen done {time.time() - t0:.0f}s", flush=True)
        queue = []
        while queue:
            if time.time() - t0 > budget_s:
                self.fail += [(n, "time budget") for n in queue]
                break
            net = queue.pop(0)
            self.routes.pop(net, None)
            if self.route_net(net) is None:
                print(f"  routed {net:28s} {time.time() - t0:6.1f}s", flush=True)
                continue
            self.routes.pop(net, None)
            hits = self.route_net(net, soft=True)
            self.routes.pop(net, None)
            if not hits:
                print(f"  FAILED {net} (blocked by fixed copper)", flush=True)
                self.fail.append((net, "unroutable"))
                continue
            for n in hits:
                self.hist[n] = self.hist.get(n, 0) + 1
                self.routes.pop(n, None)
            self.hist[net] = self.hist.get(net, 0) + 1
            if self.route_net(net) is not None:
                self.routes.pop(net, None)
                queue.append(net)
            print(f"  rip {sorted(hits)} for {net}", flush=True)
            queue += [n for n in sorted(hits, key=order_key) if n not in queue]
        return self.fail


def cell(x, y):
    return int(round((y - OY) / G)) * NX + int(round((x - OX) / G))


def line_cells(x1, y1, x2, y2):
    a, b = cell(x1, y1), cell(x2, y2)
    i1, j1, i2, j2 = a % NX, a // NX, b % NX, b // NX
    n = max(abs(i2 - i1), abs(j2 - j1))
    if n == 0:
        return [a]
    return [(j1 + round((j2 - j1) * k / n)) * NX + i1 + round((i2 - i1) * k / n) for k in range(n + 1)]


def bbox_states(st):
    cs = [s % N for s in st] or [0]
    is_ = [c % NX for c in cs]
    js = [c // NX for c in cs]
    return min(is_), min(js), max(is_), max(js)


# ----------------------------------------------------------------------------- output
def split_tees(conns):
    """KiCad joins tracks only at their ends: split a segment wherever another segment of the same net
    ends on it (a T-junction), and wherever one of the net's vias sits on it."""
    pts = {}
    for c in conns:
        for L, x1, y1, x2, y2 in c["segs"]:
            pts.setdefault(L, set()).update({(round(x1, 4), round(y1, 4)), (round(x2, 4), round(y2, 4))})
        for x, y in c["vias"]:
            for L in ALL:
                pts.setdefault(L, set()).add((round(x, 4), round(y, 4)))
    out = []
    for c in conns:
        segs = []
        for L, x1, y1, x2, y2 in c["segs"]:
            dx, dy = x2 - x1, y2 - y1
            L2 = dx * dx + dy * dy
            cuts = []
            for px, py in pts.get(L, ()):
                if L2 == 0:
                    continue
                t = ((px - x1) * dx + (py - y1) * dy) / L2
                if 1e-6 < t < 1 - 1e-6 and math.hypot(x1 + t * dx - px, y1 + t * dy - py) < 1e-4:
                    cuts.append((t, px, py))
            prev = (x1, y1)
            for _, px, py in sorted(cuts):
                segs.append((L,) + prev + (px, py))
                prev = (px, py)
            segs.append((L,) + prev + (x2, y2))
        out.append(dict(c, segs=segs))
    return out


def write(routes, path):
    routes = {n: split_tees(cs) for n, cs in routes.items()}
    for n, cs in routes.items():
        if netclass(n) == "RF":
            for c in cs:
                c["width"] = min(c["width"], RF_TRACK)
    txt = open(path).read()
    netnum = {m.group(2): int(m.group(1)) for m in re.finditer(r'^\(net (\d+) "((?:[^"\\]|\\.)*)"\)', txt, re.M)}
    txt = txt.replace('(rev "A-place1")', '(rev "A-route1")').replace("Placement only: not routed.", "Routed by gen/route.py.")
    lines = [ln for ln in txt.rstrip().split("\n") if not ln.startswith(("(segment ", "(via "))]
    assert lines[-1] == ")"
    out = []
    ns = uuid.UUID("6d1c6c1e-6c7e-4b8e-9a59-1f6a1b0e7a11")
    for net in sorted(routes):
        for k, c in enumerate(routes[net]):
            for L, x1, y1, x2, y2 in c["segs"]:
                u = uuid.uuid5(ns, f"s{net}{k}{x1}{y1}{x2}{y2}{L}")
                out.append(f'(segment (start {x1:.4f} {y1:.4f}) (end {x2:.4f} {y2:.4f}) (width {c["width"]}) '
                           f'(layer "{LAYER_NAMES[L]}") (net {netnum[net]}) (uuid "{u}"))')
            for x, y in c["vias"]:
                u = uuid.uuid5(ns, f"v{net}{k}{x}{y}")
                out.append(f'(via (at {x:.4f} {y:.4f}) (size {VIA[0]}) (drill {VIA[1]}) (layers "F.Cu" "B.Cu") '
                           f'(net {netnum[net]}) (uuid "{u}"))')
    open(path, "w").write("\n".join(lines[:-1] + out + [")"]) + "\n")
    js = {n: [dict(width=c["width"], segs=c["segs"], vias=c["vias"]) for c in conns] for n, conns in routes.items()}
    json.dump(js, open(os.path.join(KDIR, "routes.json"), "w"), indent=0)


def main():
    t0 = time.time()
    global KL
    KL = (pcbnew.F_Cu, pcbnew.B_Cu, pcbnew.In2_Cu)
    bd = Board(BOARD)
    print(f"loaded {len(bd.pads)} pads, {len(bd.fixed)} objects in {time.time() - t0:.1f}s", flush=True)
    r = Router(bd)
    fail = r.run()
    segs = sum(len(c["segs"]) for cs in r.routes.values() for c in cs)
    vias = sum(len(c["vias"]) for cs in r.routes.values() for c in cs)
    length = sum(math.dist((x1, y1), (x2, y2)) for cs in r.routes.values() for c in cs for _, x1, y1, x2, y2 in c["segs"])
    write(r.routes, BOARD)
    print(f"{len(r.routes)} nets routed, {segs} segments, {vias} vias, {length:.0f} mm of track; "
          f"{len(fail)} failure(s) {fail}; {time.time() - t0:.0f}s")
    sys.exit(1 if fail else 0)


if __name__ == "__main__":
    main()
