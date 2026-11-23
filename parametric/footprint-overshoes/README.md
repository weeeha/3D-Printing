# Footprint overshoes

CadQuery + shapely sources for 3D-printable TPU overshoes with stamp soles (spec: `My Art Projects/docs/2026-11-22-footprint-overshoes-design.md`).
Status: the Vessi Classic Chelsea US 10 is scanned and in use. The Courtside is not scanned yet, so the base is sized to the Chelsea alone and no toe spacer exists (once a second outline is given, every shoe shorter than the pocket gets its own spacer). Built so far: base, reversed-steps stamp, watch-band straps, fit coupon, the preview build and the 1:1 paper template. Not printed yet.

## Setup

```bash
python3.12 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python -m pytest
```

`conftest.py` puts `~/ClaudeCode Projects/cad-skill` (override with `CAD_SKILL`) and this folder on `sys.path`.

## Layout

- `overshoe/params.py`: every number from the spec.
- `overshoe/outline.py`: sole outlines (load JSON, trace a scan, placeholder, pocket, mirror, turn 180, bed fit).
- `inputs/vessi-chelsea-10.json`: real Chelsea US 10 outline and rocker profile (284 x 103 mm). The scan files themselves are never committed.
- Print-ready `.3mf` files go in `print/footprint-overshoes/<set>/`. No export runs while a placeholder outline is in use.

## Build

The build tests and the renders need an unlocked display (they render offscreen through the GPU). On a locked Mac run `caffeinate -u -t 1` first to wake it.

```bash
.venv/bin/python build.py --set first-test --side right --out out/
```

The first-test set takes about a minute. Options:

- `--set first-test`: the only set for now; `--set all` is refused until the animal stamps exist.
- `--side right|left|both`: which foot. Right is the default. The left base and stamp are the right ones on the mirrored pocket, checked and clipped against the mirrored outline.
- `--outline PATH` (repeatable): sole outline JSON. It replaces the default Chelsea. The first outline also supplies the reversed-steps sole and the rocker.
- `--placeholder`: adds the 305 x 112 stand-in for the unscanned Courtside. The paper template is then stamped PLACEHOLDER on every sheet.
- `--export-3mf`: writes print-ready `.3mf` files to `print/footprint-overshoes/<set>/` (override with `--print-dir PATH`). It refuses, with a non-zero exit, while any input outline is a placeholder.

## Outputs (all in `out/`, which is not committed)

- `<part>.stl` and `<part>.png`: every part and an isometric render. Parts: `base_<side>`, `stamp_reversed_<side>`, `strap_instep_<side>`, `strap_heel_<side>`, `peg`, `keeper`, `coupon`, plus `toe_spacer_<shoe>_<side>` for every shoe shorter than the pocket by more than the 3 mm clearance (listed in `report.json` under `toe_spacers`).
- `assembly_<side>`: base and stamp in one mesh, for looking at only. The base floor bottom is at z=0 and the stamp hangs below it, so they stack with no transform.
- `stamp_reversed_<side>_tread.png`: the stamp turned over, to show the ground face.
- `outlines-1to1.pdf`: US Letter sheets with a 10 mm overlap, a 100 mm check square and cut marks on every sheet, each labelled RIGHT foot. The check square takes the first corner of the sheet's printable area that no outline touches (3 mm clear); if every corner is drawn on, it goes in the emptiest corner, dashed and light grey. Print at 100% (actual size), measure the check square, cut on the marks and tape the sheets. It shows the Chelsea sole, the base outer outline, the stamp's ground face and the four bolt holes in one frame, so Nick can stand on it.
- `report.json`: per part the bounding box, `qty` and `qty_per` (prints needed: per foot or in total), estimated grams, printer (P1S if the footprint fits 256 mm with a 5 mm margin at its best angle, else Chiron), the bed angle and any stamp rule violations. At the top: outline sources, `placeholder`, `courtside` (the second outline's file name, `placeholder stand-in`, or `not scanned`), `toe_spacers`, `bolts` (M5 length for each of the four holes, per side, in the order heel-left, heel-right, ball-left, ball-right), `bolt_shopping_pair`, `nuts_pair` and `pdf` (file and sheet count). The build exits 1 with a warning if a part fits neither bed.

The gram estimate is TPU 95A at 1.21 g/cm3: four 0.42 mm walls over the whole surface, five 0.2 mm solid layers top and bottom, and 25% gyroid in the rest. It is an estimate for checking the 700 g budget, not a slicer figure.

## Bolts and shopping list

Each foot takes 4 countersunk M5 bolts and 4 M5 hex nuts. The length is chosen per hole by `overshoe.base.bolt_lengths`: the shortest of 12, 16, 20, 25 or 30 mm whose tip passes the nut's far face by at least 1 mm and stays at least 3 mm above the ground face.

This replaces the plan's "one bolt length, M5 x 16". The contoured footbed makes the floor thicker at the holes (9.3 mm at the heel, 12.5 mm at the ball on the Chelsea, against the flat 8 mm), so M5 x 16 would end 0.5 mm past the nut at the heel and inside it at the ball. With the real Chelsea every hole comes out at M5 x 20. (A flat 8 mm floor, as on the unrocked placeholder, still gives M5 x 16.)

For one pair of feet with the Chelsea (`report.json` has the same table under `bolt_shopping_pair`):

| Item | Count |
|---|---|
| M5 x 20 countersunk bolt | 8 |
| M5 hex nut (8 mm across flats, 4 mm thick) | 8 |

The bolt holes in the stamp are blind: they stop 1 mm past each bolt tip (and never lower than 3 mm above the ground face), so nothing opens through the sole and snow or mud cannot pack up to the bolt tip.

## Prints for one pair

| Part | Per foot | Pair |
|---|---|---|
| base | 1 | 2 |
| stamp | 1 | 2 |
| instep strap | 1 | 2 |
| heel strap | 1 | 2 |
| peg | 2 | 4 |
| keeper | 2 | 4 |
| toe spacer | 1 per shoe shorter than the pocket | |
| fit coupon | | 1 in total |

`peg` and `keeper` are exported once; print as many as the table says.

## Strap anchor: a stopper, not a wrap

The strap tip does not wrap round the wall. It works as a stopper:

1. Thread the plain tip out through the 4 mm slot from the inside of the wall.
2. Fold it back on itself outside the wall, on the side that faces the shoe (+Z in the print).
3. Snap the tip's 4.2 mm hole over the body peg, 14 mm further along the strap.
4. Done: the lump (two strap layers plus the peg head standing above the tip, 7.0 mm) is much thicker than the 4 mm slot, so it cannot pull back through it.

The test measures that thickness on the mesh and requires at least slot height plus 2.5 mm.

## After the fit print

The strap lengths live in `overshoe/straps.py` as `strap_lengths` (instep 260 mm, heel 220 mm, both untested). Print the coupon first, then adjust the two numbers once the instep and heel straps have been tried on the real shoe, and rebuild.

## Tests

```bash
.venv/bin/python -m pytest -W error
```

The build tests run one full first-test build per module, so the suite takes a minute or two.
