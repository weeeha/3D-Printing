"""Sole outlines: load, scan trace, placeholder, pocket, mirror, turn, bed fit.

Frame for every outline: shapely Polygon, mm, +X toward the toe, +Y toward the
wearer's left, origin at the outline's bbox centre.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Literal

import numpy as np
import trimesh
from scipy import ndimage
from shapely import affinity
from shapely.geometry import Polygon, box as sbox
from shapely.geometry.polygon import orient
from shapely.ops import unary_union

from outline_from_scan import align_and_scale, rotate_min_square  # cad-skill (see conftest.py)

from .params import P

Side = Literal["left", "right"]

PLACEHOLDERS: set[Polygon] = set()
SMOOTH = 1.5          # mm, open-then-close radius for traced outlines
ISLAND_MIN_CELLS = 100  # 1 cm2 on the 1 mm grid


def _recentre(poly: Polygon) -> Polygon:
    minx, miny, maxx, maxy = poly.bounds
    return affinity.translate(poly, -(minx + maxx) / 2, -(miny + maxy) / 2)


def _as_polygon(geom) -> Polygon:
    if geom.geom_type == "MultiPolygon":
        geom = max(geom.geoms, key=lambda g: g.area)
    return Polygon(geom.exterior.coords)


def _load_frame(path: Path) -> tuple[dict, Polygon, float, float]:
    """Parse the JSON and return (data, smoothed polygon in file frame, dx, dy).

    (dx, dy) is the translation that puts the polygon's bbox centre at the origin.
    load_outline and load_rocker both use it, so they stay in one frame.
    """
    data = json.loads(Path(path).read_text())
    poly = Polygon(data["points"])
    if not poly.is_valid:
        poly = poly.buffer(0)
    poly = _as_polygon(poly.buffer(SMOOTH).buffer(-SMOOTH))
    minx, miny, maxx, maxy = poly.bounds
    return data, poly, -(minx + maxx) / 2, -(miny + maxy) / 2


def load_outline(path: Path) -> Polygon:
    """Read {"points": [[x, y], ...], "source": str}; smooth and recentre."""
    _, poly, dx, dy = _load_frame(path)
    return orient(affinity.translate(poly, dx, dy), 1.0)


def load_rocker(path: Path) -> list[tuple[float, float]] | None:
    """The scan's sole profile as (x, min z) pairs in the load_outline frame, or None.

    x is shifted by the same translation load_outline applies, so x=0 matches.
    """
    data, _, dx, _ = _load_frame(path)
    prof = data.get("rocker_profile_x_zmin")
    return None if prof is None else [(float(x) + dx, float(z)) for x, z in prof]


def outline_from_mesh(mesh_path: Path, zmax: float = P.heel_cup) -> Polygon:
    """Max section of a (possibly open) scan from Z 0 to zmax, toe at +X.

    Method: cad-skill align_and_scale (PCA to X, floor to Z 0), then every
    vertex at or below zmax goes on a 1 mm grid, which is closed and hole-filled.
    That works on open meshes where Mesh.section() yields no loops. More than
    one blob over 1 cm2 raises ValueError("... islands ...").
    """
    mesh = trimesh.load(str(mesh_path), force="mesh", process=False)
    if len(mesh.faces) < 200_000:  # coarse (CAD-like) meshes: densify so PCA and the grid see the surface
        mesh = mesh.subdivide_to_size(0.8)
    mesh = align_and_scale(mesh, None)
    pts = np.asarray(mesh.vertices)
    pts = pts[pts[:, 2] <= zmax][:, :2]
    if len(pts) == 0:
        raise ValueError(f"no geometry below z={zmax} mm in {mesh_path}")
    x0, y0 = pts.min(0) - 3
    gx = np.rint(pts[:, 0] - x0).astype(int)
    gy = np.rint(pts[:, 1] - y0).astype(int)
    grid = np.zeros((gx.max() + 4, gy.max() + 4), bool)
    grid[gx, gy] = True
    grid = ndimage.binary_closing(grid, iterations=2)
    grid = ndimage.binary_fill_holes(grid)
    lab, n = ndimage.label(grid)
    sizes = np.asarray(ndimage.sum(grid, lab, range(1, n + 1)))
    big = int((sizes > ISLAND_MIN_CELLS).sum())
    if big > 1:
        raise ValueError(
            f"scan has {big} islands over 1 cm2 below z={zmax} mm; clean the scan "
            "(remove floating pieces) before tracing")
    keep = lab == (int(np.argmax(sizes)) + 1)
    cells = [sbox(x0 + i - .5, y0 + j - .5, x0 + i + .5, y0 + j + .5) for i, j in zip(*np.nonzero(keep))]
    # cells are centred on the sample points: erode half a cell so the extent is the sample extent
    poly = unary_union(cells).buffer(-0.5, join_style=2).buffer(0.5).buffer(-0.5).simplify(0.4)
    poly = _recentre(_as_polygon(poly))
    # toe = the wider half (the heel of a shoe is narrower than its ball)
    minx, _, maxx, _ = poly.bounds
    mid = (minx + maxx) / 2
    w_plus = poly.intersection(sbox(mid, -1e4, maxx + 1, 1e4)).area
    w_minus = poly.intersection(sbox(minx - 1, -1e4, mid, 1e4)).area
    if w_minus > w_plus:
        poly = affinity.rotate(poly, 180, origin=(0, 0))
    return orient(poly, 1.0)


def placeholder_outline(length: float = 305.0, width: float = 112.0) -> Polygon:
    """Superellipse (exponent 2.5), toe end 1.15 times wider than the heel. Tracked in PLACEHOLDERS."""
    n = 2.5
    t = np.linspace(0, 2 * np.pi, 240, endpoint=False)
    c, s = np.cos(t), np.sin(t)
    x = (length / 2) * np.sign(c) * np.abs(c) ** (2 / n)
    y = (width / 2) * np.sign(s) * np.abs(s) ** (2 / n)
    k = 0.15 / 2.15  # (1 + k) / (1 - k) = 1.15
    y = y * (1 + k * x / (length / 2))
    poly = Polygon(np.column_stack([x, y]))
    minx, miny, maxx, maxy = poly.bounds
    poly = affinity.scale(poly, yfact=width / (maxy - miny), origin=(0, 0))
    poly = orient(_recentre(poly), 1.0)
    PLACEHOLDERS.add(poly)
    return poly


def pocket_outline(shoes: list[Polygon], clearance: float = P.clearance) -> Polygon:
    """Heels aligned, shoes unioned, grown by clearance, recentred."""
    heel = min(s.bounds[0] for s in shoes)
    aligned = [affinity.translate(s, heel - s.bounds[0], 0) for s in shoes]
    union = unary_union(aligned).buffer(clearance, join_style=1)
    return orient(_recentre(_as_polygon(union)), 1.0)


def mirror(poly: Polygon) -> Polygon:
    """Flip Y (left sole from right sole)."""
    return orient(affinity.scale(poly, yfact=-1, origin=(0, 0)), 1.0)


def turn_180(poly: Polygon) -> Polygon:
    """Rotate 180 degrees about the centroid (toe becomes heel)."""
    return affinity.rotate(poly, 180, origin="centroid")


def bed_fit(poly: Polygon, bed: float, margin: float = P.bed_margin) -> tuple[bool, float]:
    """(fits, angle_deg): best rotation of poly grown by margin against a square bed."""
    angle, side = rotate_min_square(poly, margin)
    return side <= bed, angle
