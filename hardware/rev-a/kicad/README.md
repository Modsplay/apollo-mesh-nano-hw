# Rev A: KiCad 8 project (schematic, routed board, fab outputs)

Open `apollo-mesh-nano.kicad_pro` in **KiCad 8 or newer**. The root sheet links five sub-sheets:

| Sheet | File | Contents |
|---|---|---|
| Power In | `power_in.kicad_sch` | USB-C sink, TVS, BQ25185 charger, VSET/ISET DIP selection, STAT, VBUS detect |
| Battery | `battery.kicad_sch` | JST-PH input, three-way charge interlock, LM66100 ideal-diode OR, switched battery sense |
| Regulator | `regulator.kicad_sch` | TPS63900 3.3 V buck-boost, measurement jumper, bulk capacitance |
| MCU RF | `mcu_rf.kicad_sch` | RAK11720, SKY13351 LoRa antenna switch + inverter, π networks, U.FL, BLE antenna |
| IO | `io.kicad_sch` | User/reset buttons, LED, Tag-Connect SWD, UART pads, TPS22916 expansion port, JST-SH |

**87 parts, 64 nets.** No KiCad needed to look: `preview/index.html` shows every sheet.
`netlist.md` lists every net, and `bom-generated.csv` is the schematic BOM.

## How it's built

The project is **generated** from `gen/design.py` (the netlist, as readable Python) and
`gen/symbols.py` (symbols, with pin numbers taken from the datasheets). Edit those, then:

```bash
python3 gen/gen.py              # schematic, project (net classes, rules), previews, netlist, BOM
python3 gen/check.py            # independent check: re-parses the .kicad_sch files, verifies 33 design intents
python3 gen/check_footprints.py # every symbol pin has a pad in its footprint
python3 gen/pcb.py              # board: outline, stackup, placement, planes, keepouts, preview/pcb.html
python3 gen/check_pcb.py        # independent check of the board against the schematic
python3 gen/route.py            # routes every net into the board (about 4 minutes)
python3 gen/fab.py              # ../fab/: Gerbers + drill (zipped), pick-and-place, BOM, STEP
python3 gen/pcbway.py           # ../fab/pcbway/: assembler BOM (MPNs, gen/parts.py) + centroid file
```

`route.py` and `fab.py` need KiCad installed (they run in its Python, through the Flatpak, and use `gcc` from
it to build the router's search core, `gen/astar.c`). `pcb.py` writes an unrouted board, so run `route.py`
after it every time.

The footprint scripts, `gen.py` and `pcb.py` download KiCad library footprints from the official repository
once, into `~/.cache/apollo-mesh-nano-fp` (`--cache DIR`, or `APOLLO_FP_CACHE` for `gen.py`, to change).

KiCad's own checks, with the KiCad CLI (10.0.9, Flatpak):

```bash
flatpak run --command=kicad-cli org.kicad.KiCad sch erc apollo-mesh-nano.kicad_sch
```

```bash
flatpak run --command=kicad-cli org.kicad.KiCad pcb drc --schematic-parity --refill-zones apollo-mesh-nano.kicad_pcb
```

Last result, on the routed board:
- ERC: 0 violations.
- DRC: 0 violations of any severity (warnings included), 0 unconnected items, 0 schematic-parity issues.

Every pin connects through a short stub to a net label: a local label if the net stays on one
sheet, a global label if it crosses sheets. Connectivity is exact, but the drawing is
label-style rather than wired. Once the netlist settles, it's fine to switch to hand editing in
KiCad and stop regenerating.

## Board (`apollo-mesh-nano.kicad_pcb`): placed and routed

30 × 45 mm, 4 layers, 1 oz copper on all four. Every footprint has its nets and its schematic UUID path. RF, antennas and
connectors are hand-placed; the rest is auto-placed next to the pads it connects to. `check_pcb.py` verifies:
- pad connectivity equals the schematic, pin for pin
- every footprint is linked to its symbol
- no courtyard overlaps
- everything is inside the outline
- the antenna keepouts are clear
- no drilled hole sits under a part on the other side

The placement and rules are explained in `../floorplan.md`.

### Routing (`gen/route.py`)

KiCad has no autorouter of its own, and Freerouting couldn't run here, so the board is routed by
`gen/route.py`, a grid router written for this board:
- It reads the exact pad shapes, holes and keepouts from KiCad (pcbnew). Clearances are measured on
  signed-distance fields, so they hold exactly at every grid point (50 µm grid).
- Order:
  - The RF nets go first, on F.Cu only, over the solid In1 ground. They're routed with room for 0.3 mm and
    written at 0.2 mm, the 50 Ω GCPW width on the placeholder stackup (`tools/gcpw.py`).
  - Every GND pad then gets a via to the In1 plane.
  - Everything else is routed by negotiated congestion (PathFinder): nets may share space at a rising
    price until none overlap. A final pass re-routes anything left with exact rules and rip-up.
  - Power nets are then widened where there's room.
- Layers:
  - F.Cu and B.Cu carry most of the routing.
  - In2.Cu (the 3V3 pour) carries tracks where the outer layers run out, at an extra cost, and more so for
    power nets.
  - In1.Cu is never routed: it's the unbroken RF reference.
  - 3V3 is routed as a net, so it stays connected however the In2 pour is cut.
- Under the RAK11720 there are no top-side tracks or vias, only the GND pour (keepout "U1 underside").
- Last run: 68 nets, about 1,500 mm of track, about 270 vias, 0 failures.
  - Widths: 0.15 mm for signals; power nets 0.2–0.3 mm where it fits, necking to 0.15 mm at fine-pitch
    pins.
  - RF: 0.3 mm (0.2 mm into the SKY13351, and 0.12 mm on its 1.2 mm input stub at the 0.35 mm-pitch pins).

Review it in KiCad before ordering. It's a first routing, made to pass DRC, not hand-optimised. See
`docs/open-issues.md` (Layout) for what a human should look at.

### Fabrication outputs (`../fab/`)

`apollo-mesh-nano-gerbers.zip` contains Gerber X2 files for the 4 copper layers and the mask, paste, silk
and outline layers, plus separate PTH/NPTH Excellon drill files. Upload it as is. Also in `../fab/`: the
pick-and-place file (`-pos.csv`, both sides), the fitted-parts BOM (`-bom.csv`) and a STEP model.
`../fab/pcbway/` has the turnkey-assembly versions: a BOM with a manufacturer part number or a full passive
specification on every line (from `gen/parts.py`), and a centroid file in mm from the board's lower-left
corner. How to order, with every option to tick, is in `../ORDERING.md`.

Validated with KiCad 10.0.9 (ERC, DRC with schematic parity and refilled zones), see above. The files are written in KiCad 8
format, so KiCad 8, 9 and 10 can all open them. Notes from that first KiCad pass, all handled in the generator:
- The TI antenna uses a project copy (`TI_SWRA416_868-915MHz_PadCopper`) whose helix copper is pads of
  the feed net. KiCad's original draws it as net-less lines, which DRC reports as shorts.
- `apollo-mesh-nano.kicad_dru` grants the GCT USB-C land pattern its 0.194 mm peg-to-pad spacing. Every
  other hole keeps the 0.25 mm minimum.
- Solder jumpers, the Tag-Connect footprint and the PCB antenna are marked "not in BOM" (they're board copper only).
- The outer GND pours connect to through-hole pads only. Every SMD ground pad has its own via to In1,
  so there are no thermal spokes to starve, and less tombstoning risk on 0402 parts. The USB-C shell
  pins join the pours solidly.
