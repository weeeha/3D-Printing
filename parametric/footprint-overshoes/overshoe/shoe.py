"""Shoe solids as voxel occupancy grids, in the outline frame (+X toe, +Y wearer's left,
z=0 at the sole bottom).

occ[i, j, k] is True when the voxel centre origin + (i, j, k) * pitch is inside the shoe.
Origins sit on the pitch lattice (multiples of pitch), so shoes shifted by heel_shift
share one grid exactly.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np
import shapely
from scipy import ndimage
from shapely.geometry import Polygon, box as sbox
from shapely.ops import unary_union

from .outline import _as_polygon, placeholder_outline
from .params import P

INPUTS = Path(__file__).resolve().parent.parent / "inputs"
PLACEHOLDER_HEIGHT = 70.0
PLACEHOLDER_CROWN = 35.0


@dataclass(frozen=True)
class Shoe:
    name: str
    outline: Polygon
    rocker: list[tuple[float, float]] | None
    occ: np.ndarray
    origin: tuple[float, float, float]
    pitch: float
    placeholder: bool


def _snap(v: float, pitch: float) -> float:
    return float(np.floor(v / pitch + 1e-9) * pitch)


def solid(occ: np.ndarray) -> np.ndarray:
    """The largest 6-connected piece of occ with its internal voids filled."""
    lab, n = ndimage.label(occ)
    if n > 1:
        sizes = ndimage.sum(occ, lab, range(1, n + 1))
        occ = lab == (int(np.argmax(sizes)) + 1)
    return ndimage.binary_fill_holes(occ)


def load_shoe(stem: str, pitch: float = P.pitch) -> Shoe:
    """Read inputs/<stem>.npz and resample (nearest voxel) to pitch."""
    with np.load(INPUTS / f"{stem}.npz") as z:
        shape = tuple(int(n) for n in z["shape"])
        src = np.unpackbits(z["occ"])[: int(np.prod(shape))].reshape(shape).astype(bool)
        src_origin = np.asarray(z["origin"], float)
        src_pitch = float(z["pitch"])
        outline = Polygon(z["outline"])
        rocker = [(float(x), float(h)) for x, h in z["rocker"]] or None
    extent = src_origin + np.asarray(shape) * src_pitch
    origin = np.array([_snap(o, pitch) for o in src_origin])
    n = np.ceil((extent - origin) / pitch).astype(int)
    idx = []
    for ax in range(3):
        c = origin[ax] + np.arange(n[ax]) * pitch
        s = np.rint((c - src_origin[ax]) / src_pitch).astype(int)
        valid = (s >= 0) & (s < shape[ax])
        idx.append((np.clip(s, 0, shape[ax] - 1), valid))
    occ = src[np.ix_(idx[0][0], idx[1][0], idx[2][0])]
    occ &= idx[0][1][:, None, None] & idx[1][1][None, :, None] & idx[2][1][None, None, :]
    if pitch != src_pitch:
        occ = solid(occ)  # nearest-voxel sampling can drop the one cell that joined a thin spike
    return Shoe(stem, outline, rocker, occ, tuple(float(o) for o in origin), float(pitch), False)


def placeholder_shoe(pitch: float = P.pitch) -> Shoe:
    """Synthetic Courtside stand-in: the placeholder outline extruded 70 mm, with the toe
    box (past 55 % of the length) crowned at 35 mm. Tests and previews only."""
    outline = placeholder_outline()
    minx, miny, maxx, maxy = outline.bounds
    origin = np.array([_snap(minx, pitch), _snap(miny, pitch), 0.0])
    nx = int(np.ceil((maxx - origin[0]) / pitch)) + 1
    ny = int(np.ceil((maxy - origin[1]) / pitch)) + 1
    nz = int(np.floor(PLACEHOLDER_HEIGHT / pitch)) + 1
    xs = origin[0] + np.arange(nx) * pitch
    ys = origin[1] + np.arange(ny) * pitch
    gx, gy = np.meshgrid(xs, ys, indexing="ij")
    inside = shapely.contains_xy(outline, gx, gy)
    f = (gx - minx) / (maxx - minx)
    t = np.clip((f - 0.50) / 0.15, 0.0, 1.0)
    height = PLACEHOLDER_HEIGHT + (PLACEHOLDER_CROWN - PLACEHOLDER_HEIGHT) * (3 * t**2 - 2 * t**3)
    zs = np.arange(nz) * pitch
    occ = inside[:, :, None] & (zs[None, None, :] <= height[:, :, None])
    return Shoe("placeholder", outline, None, occ, tuple(float(o) for o in origin), float(pitch), True)


def _heel(s: Shoe) -> float:
    """World x of the shoe's rearmost occupied voxel centre."""
    return s.origin[0] + int(np.nonzero(s.occ.any(axis=(1, 2)))[0].min()) * s.pitch


def heel_shift(shoes: list[Shoe]) -> list[float]:
    """X shift per shoe that puts every heel (min occupied x) at the rearmost one."""
    heels = [_heel(s) for s in shoes]
    ref = min(heels)
    return [ref - h for h in heels]


def union_occupancy(shoes: list[Shoe]) -> tuple[np.ndarray, tuple[float, float, float]]:
    """Heels aligned (heel_shift), all shoes OR-ed on one grid; returns (occ, origin)."""
    pitches = {s.pitch for s in shoes}
    if len(pitches) != 1:
        raise ValueError(f"shoes have different pitches: {sorted(pitches)}")
    p = pitches.pop()
    shifts = heel_shift(shoes)
    origins = [np.array([s.origin[0] + dx, s.origin[1], s.origin[2]]) for s, dx in zip(shoes, shifts)]
    lo = np.min(origins, axis=0)
    hi = np.max([o + np.asarray(s.occ.shape) * p for o, s in zip(origins, shoes)], axis=0)
    shape = np.rint((hi - lo) / p).astype(int)
    out = np.zeros(tuple(shape), bool)
    for o, s in zip(origins, shoes):
        i, j, k = np.rint((o - lo) / p).astype(int)
        out[i:i + s.occ.shape[0], j:j + s.occ.shape[1], k:k + s.occ.shape[2]] |= s.occ
    return out, tuple(float(v) for v in lo)


def lower_envelope_rocker(shoes: list[Shoe]) -> list[tuple[float, float]]:
    """Pointwise minimum of the shoes' rockers after heel alignment, shifted so its minimum
    is 0. Shoes without a rocker (the placeholder) are skipped. One shoe: its own rocker."""
    shifts = heel_shift(shoes)
    curves = [(np.array(s.rocker, float) + (dx, 0.0)) for s, dx in zip(shoes, shifts) if s.rocker]
    if not curves:
        raise ValueError("none of the shoes has a rocker profile")
    if len(curves) == 1:
        only = next(s for s in shoes if s.rocker)
        return list(only.rocker)
    xs = np.unique(np.concatenate([c[:, 0] for c in curves]))
    env = []
    for x in xs:
        zs = [np.interp(x, c[:, 0], c[:, 1]) for c in curves if c[0, 0] - 1e-9 <= x <= c[-1, 0] + 1e-9]
        env.append(min(zs))
    base = min(env)
    return [(float(x), float(z - base)) for x, z in zip(xs, env)]


def section(shoe: Shoe, z: float, z_to: float | None = None) -> Polygon:
    """Polygon of the occupied cells at height z (nearest layer), cells as boxes (the surface marching cubes puts halfway to the empty neighbour).

    With z_to, the footprint of every layer from z to z_to (the shoe seen from above)."""
    p = shoe.pitch
    nz = shoe.occ.shape[2]
    k0 = int(np.clip(round((z - shoe.origin[2]) / p), 0, nz - 1))
    k1 = k0 if z_to is None else int(np.clip(round((z_to - shoe.origin[2]) / p), 0, nz - 1))
    layer = shoe.occ[:, :, k0:k1 + 1].any(axis=2)
    cells = [sbox(shoe.origin[0] + i * p - p / 2, shoe.origin[1] + j * p - p / 2,
                  shoe.origin[0] + i * p + p / 2, shoe.origin[1] + j * p + p / 2)
             for i, j in zip(*np.nonzero(layer))]
    if not cells:
        raise ValueError(f"no occupied cells at z={z}")
    return _as_polygon(unary_union(cells))
