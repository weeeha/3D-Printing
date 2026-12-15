"""Shared test helpers."""
import tempfile
from pathlib import Path

import cadquery as cq
import trimesh


def to_mesh(wp: cq.Workplane, tolerance: float = 0.2) -> trimesh.Trimesh:
    """Export a Workplane to a temporary STL (coarse tessellation) and load it."""
    with tempfile.TemporaryDirectory() as d:
        path = Path(d) / "part.stl"
        cq.exporters.export(wp, str(path), tolerance=tolerance, angularTolerance=0.3)
        return trimesh.load(str(path), force="mesh")


def toe_direction(poly) -> int:
    """+1 when the wider end (by area) is at +X, else -1."""
    from shapely.geometry import box
    minx, miny, maxx, maxy = poly.bounds
    mid = (minx + maxx) / 2
    plus = poly.intersection(box(mid, miny - 1, maxx + 1, maxy + 1)).area
    minus = poly.intersection(box(minx - 1, miny - 1, mid, maxy + 1)).area
    return 1 if plus >= minus else -1


def arch_side(poly) -> int:
    """+1 when the +Y side has the deeper waist notch, else -1.

    Waist band = 45-65% of the length from the toe. Notch depth on a side = how far the
    boundary there sits inside the outline's own extreme on that side.
    """
    import numpy as np
    from shapely.geometry import LineString
    toe = toe_direction(poly)
    minx, miny, maxx, maxy = poly.bounds
    length = maxx - minx
    start, end = (minx, maxx) if toe > 0 else (maxx, minx)
    top, bottom = [], []
    for f in np.linspace(0.45, 0.65, 21):
        x = start + (end - start) * f
        hit = poly.intersection(LineString([(x, miny - 1), (x, maxy + 1)]))
        top.append(hit.bounds[3])
        bottom.append(hit.bounds[1])
    depth_plus = maxy - min(top)
    depth_minus = max(bottom) - miny
    return 1 if depth_plus >= depth_minus else -1


def pdf_sheets(path):
    """Per sheet of a tile_pdf file: dict(square=shapely box in pt, area=printable-area box in pt,
    paths={rgb: [LineString]} in pt, dashed=bool, text=str)."""
    import re

    import pypdf
    from shapely.geometry import LineString, box as sbox

    sheets = []
    for page in pypdf.PdfReader(path).pages:
        data = page.get_contents().get_data().decode("latin1")
        ax, ay, aw, ah = (float(v) for v in re.search(r"n ([\d.]+) ([\d.]+) ([\d.]+) ([\d.]+) re W\* n", data).groups())
        sx, sy, sw, sh = (float(v) for v in re.search(r"n ([\d.]+) ([\d.]+) (283\.\d+) (283\.\d+) re S", data).groups())
        paths, colour = {}, None
        for line in data.splitlines():
            m = re.fullmatch(r"([\d.]+) ([\d.]+) ([\d.]+) RG", line.strip())
            if m:
                colour = tuple(round(float(g), 2) for g in m.groups())
            elif line.endswith(" l h"):
                pts = [(float(x), float(y)) for x, y in re.findall(r"(-?[\d.]+) (-?[\d.]+) [ml]\b", line)]
                paths.setdefault(colour, []).append(LineString(pts))
        sheets.append(dict(square=sbox(sx, sy, sx + sw, sy + sh), area=sbox(ax, ay, ax + aw, ay + ah), paths=paths,
                           dashed="[4 3] 0 d" in data, text=page.extract_text()))
    return sheets


def square_touches_paths(sheet, clear_mm: float = 3.0) -> bool:
    """True when the check square, grown by clear_mm, meets any path drawn inside the printable area."""
    zone = sheet["square"].buffer(clear_mm * 72 / 25.4)
    return any(zone.intersects(p.intersection(sheet["area"])) for ps in sheet["paths"].values() for p in ps)
