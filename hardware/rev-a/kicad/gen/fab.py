#!/usr/bin/env python3
"""Fabrication outputs for the routed board: python3 fab.py  (after route.py).

Writes hardware/rev-a/fab/:
  gerbers/      Gerber X2 for all copper, mask, paste, silk and Edge.Cuts layers, plus Excellon drill files
  apollo-mesh-nano-gerbers.zip   the same, zipped for upload to a fab
  apollo-mesh-nano-pos.csv       pick-and-place (both sides, mm)
  apollo-mesh-nano-bom.csv       BOM from the schematic (fitted parts only)
  apollo-mesh-nano.step          3D model of the assembly
Zones are filled into a temporary copy first (the board file itself is kept in KiCad 8 format, unfilled).
Runs in the KiCad Flatpak's Python, like route.py.
"""
import os
import shutil
import subprocess
import sys
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
KDIR = os.path.dirname(HERE)
OUT = os.path.join(os.path.dirname(KDIR), "fab")
NAME = "apollo-mesh-nano"

try:
    import pcbnew
except ImportError:
    os.execvp("flatpak", ["flatpak", "run", f"--filesystem={os.path.dirname(KDIR)}", "--command=python3",
                          "org.kicad.KiCad", os.path.abspath(__file__), *sys.argv[1:]])


def cli(*args):
    r = subprocess.run(["kicad-cli", *args], capture_output=True, text=True)
    if r.returncode:
        raise SystemExit(f"kicad-cli {' '.join(args[:3])} failed:\n{r.stdout}\n{r.stderr}")
    return r.stdout


def main():
    if os.path.isdir(OUT):
        shutil.rmtree(OUT)
    gdir = os.path.join(OUT, "gerbers")
    os.makedirs(gdir)
    tmp = os.path.join(OUT, ".filled")
    os.makedirs(tmp)
    # a filled copy next to the project files, so the rule file and project settings still apply
    for ext in (".kicad_pro", ".kicad_dru"):
        shutil.copy(os.path.join(KDIR, NAME + ext), os.path.join(tmp, NAME + ext))
    board = pcbnew.LoadBoard(os.path.join(KDIR, NAME + ".kicad_pcb"))
    pcbnew.ZONE_FILLER(board).Fill(board.Zones())
    filled = os.path.join(tmp, NAME + ".kicad_pcb")
    board.Save(filled)

    layers = "F.Cu,In1.Cu,In2.Cu,B.Cu,F.Mask,B.Mask,F.Paste,B.Paste,F.SilkS,B.SilkS,Edge.Cuts"
    cli("pcb", "export", "gerbers", "--layers", layers, "--subtract-soldermask", "-o", gdir, filled)
    cli("pcb", "export", "drill", "--format", "excellon", "--excellon-separate-th", "--generate-map",
        "--map-format", "pdf", "-o", gdir + os.sep, filled)
    cli("pcb", "export", "pos", "--format", "csv", "--units", "mm", "--side", "both",
        "-o", os.path.join(OUT, f"{NAME}-pos.csv"), filled)
    cli("sch", "export", "bom", "--exclude-dnp",
        "--fields", "Reference,Value,Footprint,${QUANTITY},${DNP}", "--group-by", "Value,Footprint",
        "-o", os.path.join(OUT, f"{NAME}-bom.csv"), os.path.join(KDIR, NAME + ".kicad_sch"))
    try:
        cli("pcb", "export", "step", "--subst-models", "--no-dnp", "-o", os.path.join(OUT, f"{NAME}.step"), filled)
    except SystemExit as e:  # 3D models are optional for fabrication
        print(f"note: STEP export skipped ({str(e).splitlines()[0]})")
    with zipfile.ZipFile(os.path.join(OUT, f"{NAME}-gerbers.zip"), "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted(os.listdir(gdir)):
            z.write(os.path.join(gdir, f), f)
    shutil.rmtree(tmp)
    files = sorted(os.listdir(gdir))
    print(f"OK: {len(files)} files in fab/gerbers, zip, pick-and-place, BOM -> {os.path.relpath(OUT, os.path.dirname(KDIR))}")


if __name__ == "__main__":
    main()
