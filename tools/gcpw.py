#!/usr/bin/env python3
"""50-ohm grounded coplanar waveguide (GCPW) width for the RF tracks, from the fab's stackup.

    python3 tools/gcpw.py                          # the placeholder stackup in gen/pcb.py, current RF rules
    python3 tools/gcpw.py --h 0.0994 --er 4.29     # h = L1-L2 dielectric (mm), er at ~1 GHz, from the fab
    python3 tools/gcpw.py --h 0.0994 --er 4.29 --gap 0.15

Conductor-backed CPW, quasi-static closed form (Ghione & Naldi; Wadell, "Transmission Line Design Handbook",
sec. 3.4.3). Copper thickness and solder mask are ignored. Both lower the impedance a few ohms, so treat the
result as the starting point to send the fab with "50 ohm +/-10% impedance control on the RF class", and
let their field solver set the final width.

Apply the result in hardware/rev-a/kicad/gen/gen.py (NETCLASSES "RF": clearance = gap, width) and
gen/pcb.py (STACKUP), then rerun pcb.py, route.py and fab.py.
"""
import argparse
import math


def K(k):
    """Complete elliptic integral of the first kind, by the arithmetic-geometric mean."""
    a, b = 1.0, math.sqrt(1.0 - k * k)
    for _ in range(40):
        a, b = (a + b) / 2, math.sqrt(a * b)
    return math.pi / (2 * a)


def gcpw(w, s, h, er):
    """-> (Z0 ohms, effective permittivity). w track width, s gap to coplanar ground, h height above ground."""
    k = w / (w + 2 * s)
    k3 = math.tanh(math.pi * w / (4 * h)) / math.tanh(math.pi * (w + 2 * s) / (4 * h))
    kp, k3p = math.sqrt(1 - k * k), math.sqrt(1 - k3 * k3)
    r1, r3 = K(k) / K(kp), K(k3) / K(k3p)
    eeff = (1 + er * r3 / r1) / (1 + r3 / r1)
    return 60 * math.pi / math.sqrt(eeff) / (r1 + r3), eeff


def width_for(z0, s, h, er):
    lo, hi = 0.01, 5.0            # Z falls as w grows
    for _ in range(100):
        mid = (lo + hi) / 2
        if gcpw(mid, s, h, er)[0] > z0:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--h", type=float, default=0.1, help="L1-L2 dielectric thickness, mm (placeholder 0.1)")
    ap.add_argument("--er", type=float, default=4.4, help="relative permittivity at ~1 GHz (placeholder 4.4)")
    ap.add_argument("--gap", type=float, default=0.2, help="gap to coplanar ground, mm (RF class clearance)")
    ap.add_argument("--width", type=float, default=0.3, help="current RF track width, mm (RF class)")
    ap.add_argument("--z0", type=float, default=50.0)
    a = ap.parse_args()

    z, e = gcpw(a.width, a.gap, a.h, a.er)
    print(f"stackup: h = {a.h} mm, er = {a.er}")
    print(f"current RF rule: width {a.width} mm, gap {a.gap} mm -> Z0 = {z:.1f} ohm (eeff {e:.2f})")
    for g in sorted({a.gap, 0.15, 0.2, 0.25}):
        w = width_for(a.z0, g, a.h, a.er)
        print(f"  {a.z0:.0f} ohm with gap {g:.2f} mm: width {w:.3f} mm")
    lam = 299.792458 / 915 / math.sqrt(e) * 1000
    print(f"guided wavelength at 915 MHz ~ {lam:.0f} mm: RF tracks of a few mm are electrically short")


if __name__ == "__main__":
    main()
