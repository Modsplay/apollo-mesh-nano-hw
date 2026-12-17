#!/usr/bin/env python3
"""Footprint check: every symbol pin must exist as a pad in its assigned footprint, and every
numbered pad must correspond to a symbol pin (no orphan copper). KiCad-library footprints are
fetched from the official kicad-footprints repository (cached); custom ones are read from
apollo-mesh-nano.pretty.

Usage: python3 check_footprints.py [--cache DIR]
"""
from __future__ import annotations

import argparse
import glob
import os
import sys
import urllib.parse
import urllib.request
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.abspath(os.path.join(HERE, ".."))
sys.path.insert(0, HERE)
from check import parse, find, one  # noqa: E402

RAW = "https://gitlab.com/api/v4/projects/kicad%2Flibraries%2Fkicad-footprints/repository/files/{}/raw?ref=master"


DEFAULT_CACHE = os.path.join(os.path.expanduser("~"), ".cache", "apollo-mesh-nano-fp")


def fp_path(libname, fpname, cache=DEFAULT_CACHE):
    """Local path of a footprint: project library, or the official KiCad library (downloaded once, cached).
    Returns (path, error)."""
    if libname == "apollo-mesh-nano":
        return os.path.join(OUT, "apollo-mesh-nano.pretty", fpname + ".kicad_mod"), None
    path = os.path.join(cache, libname, fpname + ".kicad_mod")
    if not os.path.exists(path):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        url = RAW.format(urllib.parse.quote(f"{libname}.pretty/{fpname}.kicad_mod", safe=""))
        try:
            data = urllib.request.urlopen(url, timeout=30).read()
        except Exception as e:  # noqa: BLE001
            return None, f"not found in KiCad library ({e})"
        open(path, "wb").write(data)
    return path, None


def load_fp(libname, fpname, cache):
    path, err = fp_path(libname, fpname, cache)
    if err:
        return None, err
    if not os.path.exists(path):
        return None, "file missing"
    tree = parse(open(path).read())
    pads = {p[1] for p in find(tree, "pad") if p[1] != ""}
    return pads, None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cache", default=DEFAULT_CACHE)
    args = ap.parse_args()

    lib = {}
    parts = defaultdict(lambda: {"pins": set(), "fp": None, "value": ""})
    for path in sorted(glob.glob(os.path.join(OUT, "*.kicad_sch"))):
        tree = parse(open(path).read())
        for s in (one(tree, "lib_symbols") or [])[1:]:
            units = {}
            for sub in find(s, "symbol"):
                tail = sub[1].rsplit("_", 2)
                if len(tail) == 3 and tail[1].isdigit():
                    units.setdefault(int(tail[1]), set()).update(one(p, "number")[1] for p in find(sub, "pin"))
            lib[s[1]] = units
        for inst in find(tree, "symbol"):
            props = {p[1]: p[2] for p in find(inst, "property")}
            ref = props["Reference"]
            unit = int(one(inst, "unit")[1])
            parts[ref]["pins"] |= lib[one(inst, "lib_id")[1]].get(unit, set())
            parts[ref]["fp"] = props.get("Footprint", "")
            parts[ref]["value"] = props.get("Value", "")

    fails = 0
    seen = {}
    for ref in sorted(parts, key=lambda r: (r.rstrip("0123456789"), int("0" + "".join(c for c in r if c.isdigit())))):
        p = parts[ref]
        fpid = p["fp"]
        if not fpid or ":" not in fpid:
            print(f"FAIL {ref}: no footprint"); fails += 1; continue
        libname, fpname = fpid.split(":", 1)
        if fpid not in seen:
            seen[fpid] = load_fp(libname, fpname, args.cache)
        pads, err = seen[fpid]
        if err:
            print(f"FAIL {ref}: {fpid}: {err}"); fails += 1; continue
        missing = p["pins"] - pads
        orphan = pads - p["pins"]
        if missing or orphan:
            fails += 1
            print(f"FAIL {ref} ({fpid}): pins without pad {sorted(missing)}; pads without pin {sorted(orphan)}")
    print(f"{len(parts)} parts, {len(seen)} distinct footprints checked, {fails} failure(s)")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
