#!/usr/bin/env python3
"""Turnkey-assembly files for PCBWay (or any assembler): python3 gen/pcbway.py  (after fab.py; plain Python).

Reads fab/apollo-mesh-nano-bom.csv and -pos.csv (from fab.py) and the board outline, and writes fab/pcbway/:
  apollo-mesh-nano-pcbway-bom.xlsx / .csv   one line per part: designators, qty, manufacturer, MPN or full
                                            passive spec, package, instructions (gen/parts.py)
  apollo-mesh-nano-pcbway-cpl.xlsx / .csv   centroid file: designator, X/Y in mm from the board's lower-left
                                            corner, layer, rotation (bottom side as seen from the top)
Fails if any fitted BOM line has no purchasing data, or if the BOM and the placement file disagree.
"""
import csv
import os
import re
import sys
import zipfile
from xml.sax.saxutils import escape

HERE = os.path.dirname(os.path.abspath(__file__))
KDIR = os.path.dirname(HERE)
FAB = os.path.join(os.path.dirname(KDIR), "fab")
OUT = os.path.join(FAB, "pcbway")
NAME = "apollo-mesh-nano"
sys.path.insert(0, HERE)
from parts import lookup, NOT_PLACED  # noqa: E402


def refs_of(s):
    return [r.strip() for r in s.split(",") if r.strip()]


def write_xlsx(path, rows, widths):
    """Minimal single-sheet .xlsx (inline strings), no third-party modules."""
    def col(i):
        s = ""
        i += 1
        while i:
            i, r = divmod(i - 1, 26)
            s = chr(65 + r) + s
        return s
    body = []
    for r, row in enumerate(rows, 1):
        cells = []
        for c, v in enumerate(row):
            ref = f"{col(c)}{r}"
            style = ' s="1"' if r == 1 else ""
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                cells.append(f'<c r="{ref}"{style}><v>{v}</v></c>')
            else:
                cells.append(f'<c r="{ref}" t="inlineStr"{style}><is><t xml:space="preserve">{escape(str(v))}</t></is></c>')
        body.append(f'<row r="{r}">{"".join(cells)}</row>')
    cols = "".join(f'<col min="{i+1}" max="{i+1}" width="{w}" customWidth="1"/>' for i, w in enumerate(widths))
    sheet = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
             '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
             f'<cols>{cols}</cols><sheetData>{"".join(body)}</sheetData></worksheet>')
    files = {
        "[Content_Types].xml": '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/><Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/><Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/></Types>',
        "_rels/.rels": '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/></Relationships>',
        "xl/workbook.xml": '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets><sheet name="Sheet1" sheetId="1" r:id="rId1"/></sheets></workbook>',
        "xl/_rels/workbook.xml.rels": '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/><Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/></Relationships>',
        "xl/styles.xml": '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><fonts count="2"><font><sz val="11"/><name val="Calibri"/></font><font><b/><sz val="11"/><name val="Calibri"/></font></fonts><fills count="2"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill></fills><borders count="1"><border/></borders><cellStyleXfs count="1"><xf/></cellStyleXfs><cellXfs count="2"><xf/><xf fontId="1" applyFont="1"/></cellXfs></styleSheet>',
        "xl/worksheets/sheet1.xml": sheet,
    }
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for n, d in files.items():
            z.writestr(n, d)


def write_both(stem, rows, widths):
    with open(stem + ".csv", "w", newline="") as f:
        csv.writer(f).writerows(rows)
    write_xlsx(stem + ".xlsx", rows, widths)


def board_origin():
    t = open(os.path.join(KDIR, NAME + ".kicad_pcb")).read()
    m = re.search(r'\(gr_rect \(start ([\d.-]+) ([\d.-]+)\) \(end ([\d.-]+) ([\d.-]+)\)[^\n]*"Edge.Cuts"', t)
    if not m:
        sys.exit("board outline (gr_rect on Edge.Cuts) not found")
    x0, y0, x1, y1 = map(float, m.groups())
    # pos.csv uses KiCad's frame with Y negated (Y up): lower-left corner = (min x, -max page y)
    return min(x0, x1), -max(y0, y1), abs(x1 - x0), abs(y1 - y0)


def main():
    bom_in = os.path.join(FAB, f"{NAME}-bom.csv")
    pos_in = os.path.join(FAB, f"{NAME}-pos.csv")
    for f in (bom_in, pos_in):
        if not os.path.exists(f):
            sys.exit(f"missing {os.path.relpath(f)}: run gen/fab.py first")
    os.makedirs(OUT, exist_ok=True)

    rows = [["Item #", "Designator", "Qty", "Manufacturer", "Mfg Part #", "Description / Value",
             "Package / Footprint", "Type", "Your Instructions / Notes"]]
    placed, missing, skipped = set(), [], []
    for r in csv.DictReader(open(bom_in)):
        refs = refs_of(r["Reference"])
        if r["Value"] in NOT_PLACED:
            skipped += refs
            continue
        info = lookup(r["Value"], r["Footprint"])
        if info is None:
            missing.append(f'{r["Reference"]} ({r["Value"]}, {r["Footprint"]})')
            continue
        fp = r["Footprint"].split(":", 1)[-1]
        rows.append([len(rows), ",".join(refs), len(refs), info["manufacturer"], info["mpn"],
                     info["description"], fp, "SMD", info["note"]])
        placed.update(refs)
    if missing:
        sys.exit("no purchasing data in gen/parts.py for:\n  " + "\n  ".join(missing))

    ox, oy, w, h = board_origin()
    cpl = [["Designator", "Mid X", "Mid Y", "Layer", "Rotation"]]
    in_pos = set()
    for r in csv.DictReader(open(pos_in)):
        ref = r["Ref"]
        in_pos.add(ref)
        if ref not in placed:
            continue
        x, y = float(r["PosX"]) - ox, float(r["PosY"]) - oy
        if not (0 <= x <= w and 0 <= y <= h):
            sys.exit(f"{ref} at ({x:.2f}, {y:.2f}) mm is outside the {w}x{h} mm board")
        rot = float(r["Rot"]) % 360
        cpl.append([ref, f"{x:.3f}", f"{y:.3f}", "Top" if r["Side"] == "top" else "Bottom", f"{rot:g}"])
    no_pos = sorted(placed - in_pos)
    if no_pos:
        sys.exit(f"in the BOM but not in the placement file: {', '.join(no_pos)}")

    write_both(os.path.join(OUT, f"{NAME}-pcbway-bom"), rows, [7, 28, 5, 20, 24, 62, 44, 6, 60])
    write_both(os.path.join(OUT, f"{NAME}-pcbway-cpl"), cpl, [12, 10, 10, 8, 9])
    top = sum(1 for c in cpl[1:] if c[3] == "Top")
    print(f"OK: {len(rows) - 1} BOM lines, {len(placed)} parts ({top} top, {len(placed) - top} bottom); "
          f"not placed: {', '.join(skipped) or 'none'} -> {os.path.relpath(OUT, os.path.dirname(KDIR))}")


if __name__ == "__main__":
    main()
