# Footprint overshoes

CadQuery + shapely sources for 3D-printable TPU overshoes with stamp soles (spec: `My Art Projects/docs/2026-11-22-footprint-overshoes-design.md`).
Status: the Vessi Classic Chelsea US 10 is scanned and in use. The Courtside is not scanned yet, so the base is sized to the Chelsea alone and no toe spacer exists. Built so far: base, reversed-steps stamp, watch-band straps, fit coupon, the preview build and the 1:1 paper template. Not printed yet.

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

```bash
.venv/bin/python build.py --set first-test --side right --out out/
```

The first-test set takes about a minute. Options:

- `--set first-test`: the only set for now; `--set all` is refused until the animal stamps exist.
- `--side right|left|both`: which foot. Right is the default.
- `--outline PATH` (repeatable): sole outline JSON. It replaces the default Chelsea. The first outline also supplies the reversed-steps sole and the rocker.
- `--placeholder`: adds the 305 x 112 stand-in for the unscanned Courtside. The paper template is then stamped PLACEHOLDER on every sheet.
- `--export-3mf`: writes print-ready `.3mf` files to `print/footprint-overshoes/<set>/` (override with `--print-dir PATH`). It refuses, with a non-zero exit, while any input outline is a placeholder.

## Outputs (all in `out/`, which is not committed)

- `<part>.stl` and `<part>.png`: every part and an isometric render. Parts: `base_<side>`, `stamp_reversed_<side>`, `strap_instep_<side>`, `strap_heel_<side>`, `peg`, `keeper`, `coupon`, plus `toe_spacer_<side>` once a second shoe is given.
- `assembly_<side>`: base and stamp in one mesh, for looking at only. The base floor bottom is at z=0 and the stamp hangs below it, so they stack with no transform.
- `stamp_reversed_<side>_tread.png`: the stamp turned over, to show the ground face.
- `outlines-1to1.pdf`: US Letter sheets with a 10 mm overlap, a 100 mm check square and cut marks on every sheet. Print at 100% (actual size), measure the check square, cut on the marks and tape the sheets. It shows the Chelsea sole, the base outer outline, the stamp's ground face and the four bolt holes in one frame, so Nick can stand on it.
- `report.json`: per part the bounding box, estimated grams, printer (P1S if the footprint fits 256 mm with a 5 mm margin at its best angle, else Chiron), the bed angle and any stamp rule violations. At the top: outline sources, `placeholder`, `courtside` (`not scanned` until one is given) and `pdf` (file and sheet count). The build exits 1 with a warning if a part fits neither bed.

The gram estimate is TPU 95A at 1.21 g/cm3: four 0.42 mm walls over the whole surface, five 0.2 mm solid layers top and bottom, and 25% gyroid in the rest. It is an estimate for checking the 700 g budget, not a slicer figure.

## After the fit print

The strap lengths live in `overshoe/straps.py` as `strap_lengths` (instep 260 mm, heel 220 mm, both untested). Print the coupon first, then adjust the two numbers once the instep and heel straps have been tried on the real shoe, and rebuild.

## Tests

```bash
.venv/bin/python -m pytest -W error
```

The build tests run one full first-test build per module, so the suite takes a minute or two.
