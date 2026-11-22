# Footprint overshoes

CadQuery + shapely sources for 3D-printable TPU overshoes with stamp soles (spec: `My Art Projects/docs/2026-11-22-footprint-overshoes-design.md`).
Status: task 1 only (parameters and sole outlines). Base, stamps, straps and `build.py` come in later tasks.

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
- Print-ready `.3mf` files go in `print/footprint-overshoes/`. No export runs while a placeholder outline is in use.
