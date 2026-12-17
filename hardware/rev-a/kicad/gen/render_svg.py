"""Minimal SVG preview of a generated sheet (no KiCad needed). Approximates KiCad's look."""
from __future__ import annotations

from xml.sax.saxutils import escape

S = 4.0  # px per mm
INK = "#7a1f1f"      # symbol body
PIN = "#a0262a"
WIRE = "#1f8a3a"
LBL = "#1b1b1b"
GLB = "#5a2ca0"
NC = "#1f4fbf"
TXT = "#333"


def _t(x, y, s, size=1.27, anchor="start", rot=0, color=TXT, weight="normal", style="normal"):
    tr = f' transform="rotate({rot} {x*S:.1f} {y*S:.1f})"' if rot else ""
    return (f'<text x="{x*S:.1f}" y="{y*S:.1f}" font-size="{size*S*1.1:.1f}" font-family="DejaVu Sans Mono, monospace" '
            f'text-anchor="{anchor}" fill="{color}" font-weight="{weight}" font-style="{style}"{tr}>{escape(s)}</text>')


def _overbar(s):
    return s.replace("~{", "/").replace("}", "")


def render(page, papers) -> str:
    pw, ph = papers[page["paper"]]
    o = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{pw*S:.0f}" height="{ph*S:.0f}" viewBox="0 0 {pw*S:.0f} {ph*S:.0f}">',
         f'<rect width="100%" height="100%" fill="#fffdf8"/>',
         f'<rect x="{10*S}" y="{10*S}" width="{(pw-20)*S}" height="{(ph-20)*S}" fill="none" stroke="#999" stroke-width="1.5"/>',
         _t(15, 18, f"Apollo Mesh Nano Rev A - {page['title']}", 3.0, weight="bold")]
    for it in page["items"]:
        k = it[0]
        if k == "title":
            o.append(_t(it[1], it[2], it[3], 2.0, weight="bold", color="#222"))
        elif k == "note":
            for i, line in enumerate(it[3].split("\n")):
                o.append(_t(it[1], it[2] + 1.6 + i * 2.0, line, 1.2, style="italic", color="#555"))
        elif k == "frame":
            _, x, y, w, h = it
            o.append(f'<rect x="{x*S:.1f}" y="{y*S:.1f}" width="{w*S:.1f}" height="{h*S:.1f}" fill="none" '
                     f'stroke="#c9c2b0" stroke-dasharray="6 4" rx="6"/>')
        elif k == "wire":
            _, a, b, c, d = it
            o.append(f'<line x1="{a*S:.1f}" y1="{b*S:.1f}" x2="{c*S:.1f}" y2="{d*S:.1f}" stroke="{WIRE}" stroke-width="1.6"/>')
        elif k == "nc":
            _, x, y = it
            r = 0.8 * S
            o.append(f'<path d="M{x*S-r:.1f},{y*S-r:.1f} L{x*S+r:.1f},{y*S+r:.1f} M{x*S-r:.1f},{y*S+r:.1f} L{x*S+r:.1f},{y*S-r:.1f}" '
                     f'stroke="{NC}" stroke-width="1.5"/>')
        elif k == "label":
            _, x, y, ang, net, glob = it
            color = GLB if glob else LBL
            anchor = "start" if ang in (0, 90) else "end"
            rot = -90 if ang in (90, 270) else 0
            pad = 0.6 if not glob else 1.4
            if ang == 0:
                tx, ty = x + pad, y + 0.45
            elif ang == 180:
                tx, ty = x - pad, y + 0.45
            elif ang == 90:
                tx, ty = x + 0.45, y - pad
            else:
                tx, ty = x + 0.45, y + pad
            if glob:
                L = len(net) * 1.05 + 1.6
                if ang in (0, 180):
                    x0 = x if ang == 0 else x - L - 0.6
                    o.append(f'<rect x="{x0*S:.1f}" y="{(y-1.0)*S:.1f}" width="{(L+0.6)*S:.1f}" height="{2.0*S:.1f}" '
                             f'fill="#f1ebfb" stroke="{GLB}" stroke-width="0.8" rx="3"/>')
                else:
                    y0 = y - L - 0.6 if ang == 90 else y
                    o.append(f'<rect x="{(x-1.0)*S:.1f}" y="{y0*S:.1f}" width="{2.0*S:.1f}" height="{(L+0.6)*S:.1f}" '
                             f'fill="#f1ebfb" stroke="{GLB}" stroke-width="0.8" rx="3"/>')
            o.append(_t(tx, ty, net, 1.15, anchor, rot, color))
        elif k == "sym":
            o.extend(_sym(*it[1:]))
    o.append("</svg>")
    return "\n".join(o)


def _sym(pl, X, Y):
    s, p = pl.sym, pl.p
    o = []
    tx = lambda x: (X + x) * S
    ty = lambda y: (Y - y) * S
    for prim in s.gfx:
        if prim[0] == "rect":
            _, a, b, c, d = prim
            fill = "#fff6d5" if s.kind == "ic" else "none"
            o.append(f'<rect x="{tx(min(a,c)):.1f}" y="{ty(max(b,d)):.1f}" width="{abs(c-a)*S:.1f}" height="{abs(d-b)*S:.1f}" '
                     f'fill="{fill}" stroke="{INK}" stroke-width="1.5"/>')
        elif prim[0] == "poly":
            pts = " ".join(f"{tx(x):.1f},{ty(y):.1f}" for x, y in prim[1])
            fill = INK if prim[2] else "none"
            o.append(f'<polyline points="{pts}" fill="{fill}" stroke="{INK}" stroke-width="1.5"/>')
        elif prim[0] == "circle":
            _, cx, cy, r = prim
            o.append(f'<circle cx="{tx(cx):.1f}" cy="{ty(cy):.1f}" r="{r*S:.1f}" fill="none" stroke="{INK}" stroke-width="1.2"/>')
    seen = set()
    for pn in pl.pins:
        dx = {0: 1, 180: -1, 90: 0, 270: 0}[pn.ang]
        dy = {0: 0, 180: 0, 90: 1, 270: -1}[pn.ang]
        x0, y0 = pn.x, pn.y
        x1, y1 = x0 + dx * pn.length, y0 + dy * pn.length
        o.append(f'<line x1="{tx(x0):.1f}" y1="{ty(y0):.1f}" x2="{tx(x1):.1f}" y2="{ty(y1):.1f}" stroke="{PIN}" stroke-width="1.3"/>')
        if (pn.x, pn.y) in seen:
            continue
        seen.add((pn.x, pn.y))
        nums = ",".join(q.num for q in pl.pins if (q.x, q.y) == (pn.x, pn.y))
        if s.show_pin_names and pn.name != "~":
            nm = _overbar(pn.name)
            if pn.ang == 0:
                o.append(_t(X + x1 + 0.6, Y - y1 + 0.45, nm, 1.1, "start", color="#333"))
            elif pn.ang == 180:
                o.append(_t(X + x1 - 0.6, Y - y1 + 0.45, nm, 1.1, "end", color="#333"))
            elif pn.ang == 90:
                o.append(_t(X + x1 + 0.4, Y - y1 - 0.6, nm, 1.1, "start", -90, "#333"))
        if s.show_pin_numbers:
            if pn.ang in (0, 180):
                mx = X + (x0 + x1) / 2
                o.append(_t(mx, Y - y0 - 0.4, nums, 0.9, "middle", color=PIN))
            else:
                o.append(_t(X + x0 - 0.4, Y - (y0 + y1) / 2, nums, 0.9, "end", color=PIN))
    for kind, tx_, ty_, txt, just in pl.text_items():
        anchor = {"left": "start", "center": "middle"}[just]
        o.append(_t(X + tx_, Y + ty_, txt, 1.2, anchor, color="#111" if kind == "ref" else "#555",
                    weight="bold" if kind == "ref" else "normal"))
    if p.dnp:
        x1, y1, x2, y2 = s.body
        o.append(f'<path d="M{tx(x1):.1f},{ty(y1):.1f} L{tx(x2):.1f},{ty(y2):.1f} M{tx(x1):.1f},{ty(y2):.1f} L{tx(x2):.1f},{ty(y1):.1f}" '
                 f'stroke="#d33" stroke-width="1.2" opacity="0.7"/>')
    return o
