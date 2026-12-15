"""Scan + outline JSON -> inputs/<stem>.npz (a bit-packed 1 mm occupancy grid of the shoe).

    python tools/make_shoe_input.py SCAN.stl OUTLINE.json --out inputs/<stem>.npz

The levelled scan (+X toe, +Y wearer's left, sole bottom z=0) is moved by the same
translation load_outline applies to the outline JSON, so the grid and the outline share
one frame. Each 1 mm z-slab of scan vertices is put on a 1 mm grid, closed (2 iterations)
and hole-filled, as outline_from_mesh does; the slabs stack into a solid. The scan is read
only: nothing but the small .npz is written.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
import trimesh
from scipy import ndimage

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))
import conftest  # noqa: E402,F401  (puts cad-skill on sys.path)
from overshoe.outline import _load_frame, load_outline, load_rocker  # noqa: E402
from overshoe.shoe import solid  # noqa: E402

ZMAX = 90        # mm, top slab
PAD = 4          # cells of empty border so closing and fill_holes see the edge
CLOSE_ITERS = 2
MAX_CLOSE = 16    # widest gap bridged: 2 * MAX_CLOSE cells
GAP_RATIO = 0.7   # a slab under this share of the one below is read as a ring with a gap
REAL_SECTION = 5000  # cells; below this the slab below is not a full shoe section


def densify(verts: np.ndarray, faces: np.ndarray, max_edge: float = 0.8, zmax: int = ZMAX) -> np.ndarray:
    """Vertices of the faces below zmax + 1 mm, subdivided until every edge is under max_edge.

    A scan's flat areas (the sole bottom) are a few big triangles whose corners alone
    would leave gaps in a slab ring; subdividing puts points all over them.
    """
    keep = verts[faces][:, :, 2].min(axis=1) <= zmax + 1
    sub_v, _ = trimesh.remesh.subdivide_to_size(verts, faces[keep], max_edge=max_edge)
    return sub_v


def fill_slab(g: np.ndarray, ref_area: int) -> np.ndarray:
    """Close the ring of points and fill it: dilate by r, fill holes, erode by r (r = 2 is the
    usual closing plus fill_holes). An open mesh leaves gaps that r = 2 cannot bridge, and the
    slab then fills to a sliver. When the filled area is under GAP_RATIO of the last good
    section (ref_area, once that was a real section), widen r in steps of 2 up to MAX_CLOSE."""
    padded = np.pad(g, MAX_CLOSE + 1)
    best = None
    # wide closings only run on scan holes (slab area under GAP_RATIO of the last good one); slab_grid logs them
    for r in range(CLOSE_ITERS, MAX_CLOSE + 1, 2):
        grown = ndimage.binary_dilation(padded, iterations=r)
        filled = ndimage.binary_erosion(ndimage.binary_fill_holes(grown), iterations=r)
        filled = filled[MAX_CLOSE + 1:-(MAX_CLOSE + 1), MAX_CLOSE + 1:-(MAX_CLOSE + 1)]
        if best is None or filled.sum() > best.sum():
            best = filled
        if ref_area < REAL_SECTION or filled.sum() >= GAP_RATIO * ref_area:
            return filled
    return best


def slab_grid(verts: np.ndarray, zmax: int = ZMAX):
    """verts (N, 3) in the outline frame -> (occ[i, j, k] bool at 1 mm, origin (x0, y0, 0))."""
    v = verts[(verts[:, 2] > -0.5) & (verts[:, 2] < zmax + 0.5)]
    x0 = int(np.floor(v[:, 0].min())) - PAD
    y0 = int(np.floor(v[:, 1].min())) - PAD
    nx = int(np.ceil(v[:, 0].max())) + PAD - x0 + 1
    ny = int(np.ceil(v[:, 1].max())) + PAD - y0 + 1
    gx = np.rint(v[:, 0]).astype(int) - x0
    gy = np.rint(v[:, 1]).astype(int) - y0
    gz = np.rint(v[:, 2]).astype(int)
    occ = np.zeros((nx, ny, zmax + 1), bool)
    gaps: list[int] = []
    ref = 0  # area of the last slab accepted as a real section
    for k in range(zmax + 1):
        sel = gz == k
        if not sel.any():
            continue
        g = np.zeros((nx, ny), bool)
        g[gx[sel], gy[sel]] = True
        occ[:, :, k] = fill_slab(g, ref)
        area = int(occ[:, :, k].sum())
        if ref >= REAL_SECTION and area < GAP_RATIO * ref:
            gaps.append(k)
        else:
            ref = area
    if gaps:
        print(f"slabs that needed a wider gap closing (scan holes): z = {gaps}")
    return occ, (float(x0), float(y0), 0.0)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("scan", type=Path)
    ap.add_argument("outline", type=Path)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args(argv)

    _, _, dx, dy = _load_frame(a.outline)
    mesh = trimesh.load(str(a.scan), force="mesh", process=False)
    verts = densify(np.asarray(mesh.vertices, float) + (dx, dy, 0.0), np.asarray(mesh.faces))
    occ, origin = slab_grid(verts)

    lab0, n0 = ndimage.label(occ)
    occ = solid(occ)
    lab, n = ndimage.label(occ)
    outline = load_outline(a.outline)
    rocker = load_rocker(a.outline)
    a.out.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(
        a.out,
        occ=np.packbits(occ.ravel()),
        shape=np.array(occ.shape),
        origin=np.array(origin),
        pitch=np.array(1.0),
        outline=np.asarray(outline.exterior.coords),
        rocker=np.array(rocker if rocker is not None else np.empty((0, 2))),
    )
    idx = np.argwhere(occ)
    ext = idx.max(0) - idx.min(0) + 1
    print(f"{a.out}: {a.out.stat().st_size / 1e6:.2f} MB, grid {occ.shape}, "
          f"extent {ext.tolist()} mm, {n} component(s) ({n0} before cleanup), {int(occ.sum())} voxels")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
