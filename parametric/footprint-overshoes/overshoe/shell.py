"""The galosh shell as a distance field round the shoe union (one TPU piece per foot).

Frame: z=0 is the floor bottom; x is the union frame (heels aligned); y mirrored for "left".
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

import logging
import warnings

import numpy as np
import trimesh
from scipy import ndimage
from skimage import measure

from .params import P
from .shoe import Shoe, lower_envelope_rocker, union_occupancy

log = logging.getLogger(__name__)
Side = Literal["right", "left"]
RAMP_LEN = 6.0                      # mm of x over which the cut rises into the toe cap
RAMP_RISE = RAMP_LEN * np.tan(np.radians(60.0))


def footbed_z(x, rocker) -> np.ndarray:
    """Floor top: P.floor + lower-envelope rocker, held flat beyond the ends."""
    r = np.asarray(rocker, float)
    return P.floor + np.interp(np.asarray(x, float), r[:, 0], r[:, 1])


def cut_height(x, length: float, x_heel: float) -> np.ndarray:
    """Wall height above the local footbed. 45 mm to f=0.25, linear to 30 mm at 0.40, 30 mm
    to toe_cap_f (0.73), then a 60 degree ramp rising over 6 mm of x, then +inf (toe cap)."""
    x = np.asarray(x, float)
    f = (x - x_heel) / length
    h = np.interp(f, [0.25, 0.40], [P.heel_h, P.side_h])
    t = x - (x_heel + P.toe_cap_f * length)
    ramp = P.side_h + np.clip(t, 0, None) * np.tan(np.radians(60.0))
    h = np.where(t > 0, ramp, h)
    return np.where(t > RAMP_LEN, np.inf, h)


@dataclass
class ShellVolume:
    shell: np.ndarray        # bool voxels of the shell (with floor and cord holes)
    shoe: np.ndarray         # bool voxels of the lifted union of shoes
    sd: np.ndarray           # signed distance to the shoe surface (mm)
    origin: np.ndarray       # x, y of voxel (0,0,0)'s centre; z is 0 (voxel k spans z = k*p to (k+1)*p)
    pitch: float
    x_heel: float
    length: float
    cut_z: np.ndarray        # (nx,) cut height in z per x column (inf over the toe cap)
    footbed: np.ndarray      # (nx,) footbed z per x column
    x_cap: float             # x of the first toe-cap column (the cap's rear edge)

    # One z convention for the field and the mesh: voxel k spans z = k*pitch .. (k+1)*pitch, so its
    # centre is z_centres[k] and the mesh floor underside is z=0. x and y use voxel centres
    # at origin + i*pitch (faces half a voxel either side).
    @property
    def z_centres(self) -> np.ndarray:
        return (np.arange(self.shell.shape[2]) + 0.5) * self.pitch

    def index_of(self, points) -> np.ndarray:
        """Fractional voxel index (i, j, k), as (3, n), of mesh-frame points."""
        q = np.atleast_2d(np.asarray(points, float))
        return np.stack([(q[:, 0] - self.origin[0]) / self.pitch,
                         (q[:, 1] - self.origin[1]) / self.pitch,
                         q[:, 2] / self.pitch - 0.5])

    def sd_at(self, points) -> np.ndarray:
        """Signed distance (mm, negative inside the shoe) at mesh-frame points."""
        return ndimage.map_coordinates(self.sd, self.index_of(points), order=1, mode="nearest")


def shell_volume(shoes: list[Shoe], side: Side, pitch: float = P.pitch) -> ShellVolume:
    occ, o = union_occupancy(shoes)
    if side == "left":
        occ = occ[:, ::-1, :]
        o = (o[0], -(o[1] + (occ.shape[1] - 1) * pitch), o[2])
    rocker = lower_envelope_rocker(shoes)
    p = pitch
    pad = int(np.ceil((P.clearance_g + P.wall_g + 3.0) / p)) + 1
    k0 = int(round((o[2] + P.floor) / p))
    if k0 < 0:
        raise ValueError("shoe sole sits below the floor bottom")
    nx, ny, nz = occ.shape
    shape = (nx + 2 * pad, ny + 2 * pad, k0 + nz + pad)
    shoe = np.zeros(shape, bool)
    shoe[pad:pad + nx, pad:pad + ny, k0:k0 + nz] = occ
    origin = np.array([o[0] - pad * p, o[1] - pad * p, 0.0])

    out = ndimage.distance_transform_edt(~shoe, sampling=p)
    inn = ndimage.distance_transform_edt(shoe, sampling=p)
    sd = np.where(shoe, -(inn - p / 2), out - p / 2).astype(np.float32)
    del out, inn

    xs = origin[0] + np.arange(shape[0]) * p
    zs = (np.arange(shape[2]) + 0.5) * p
    xo = np.nonzero(shoe.any(axis=(1, 2)))[0]
    x_heel = float(xs[xo.min()])
    length = float((xo.max() - xo.min() + 1) * p)
    fb = footbed_z(xs, rocker)
    ch = cut_height(xs, length, x_heel)
    cut_z = fb + ch
    zc = zs[None, None, :]

    outer = P.clearance_g + P.wall_g
    below_cut = zc <= cut_z[:, None, None]
    # inside skin: clearance, moving in to -lip_in over the last lip_band below the cut (a taper,
    # so the ledge is self-supporting when printed sole-down)
    t = np.clip(1.0 - (cut_z[:, None, None] - zc) / P.lip_band, 0.0, 1.0)
    t = np.where(np.isfinite(cut_z)[:, None, None], t, 0.0)
    # toe cap: its rear face is part of the opening edge, so over the first lip_band of x past the
    # ramp top the same taper runs along x (the cap's rear edge grips the instep)
    x_cap = float(xs[np.isinf(cut_z)].min())      # first toe-cap column
    tx = np.clip(1.0 - (xs - x_cap) / P.lip_band, 0.0, 1.0)
    t = np.maximum(t, np.where(np.isinf(cut_z), tx, 0.0)[:, None, None])
    if p > 1.0:     # sd steps are coarser than the 1 mm lip: skip it
        log.warning("pitch %.1f > 1: the lip is skipped (it is modelled only at pitch <= 1)", p)
        t = np.zeros_like(t)
    inner = P.clearance_g - P.lip_in * t
    shell = (sd > inner) & (sd <= outer) & below_cut

    # floor slab: under the footprint of everything the ring covers, up to the footbed
    region = (sd <= outer) & below_cut
    foot2d = ndimage.binary_fill_holes(region.any(axis=2))
    slab = foot2d[:, :, None] & (zc <= fb[:, None, None] + 1e-9) & ~shoe
    shell |= slab

    # cord holes: cylinders along Y through both walls
    xc = x_heel + P.cord_f * length
    zcen = float(footbed_z(xc, rocker)) + P.cord_z
    hole = ((xs[:, None] - xc) ** 2 + (zs[None, :] - zcen) ** 2) <= (P.cord_d / 2) ** 2
    shell &= ~hole[:, None, :]
    return ShellVolume(shell, shoe, sd, origin, p, x_heel, length, cut_z, fb, x_cap)


def build_shell(shoes: list[Shoe], side: Side, pitch: float = P.pitch) -> trimesh.Trimesh:
    """Watertight shell mesh; z=0 is the floor underside. The in-turned lip is modelled only at
    pitch <= 1 (at pitch 2 the signed distance steps by 2 mm, so it is skipped with a log warning)."""
    v = shell_volume(shoes, side, pitch)
    p = v.pitch
    vol = np.pad(v.shell, 1)           # one empty layer on every side: closed at the grid border
    with warnings.catch_warnings():     # skimage 0.25 sets .shape on arrays, which NumPy 2.5 deprecates
        warnings.simplefilter("ignore", DeprecationWarning)
        verts, faces, _, _ = measure.marching_cubes(vol.astype(np.float32), 0.5, spacing=(p, p, p),
                                                    allow_degenerate=False)
    verts = verts - p + v.origin       # undo the pad, move to world
    verts[:, 2] += p / 2               # voxel k spans k*p..(k+1)*p: floor underside on z=0
    m = trimesh.Trimesh(verts, faces, process=True)
    trimesh.smoothing.filter_taubin(m, iterations=3)
    m.fix_normals()
    parts = m.split(only_watertight=False)
    m = max(parts, key=lambda c: abs(c.volume))
    total = sum(abs(c.volume) for c in parts)
    assert abs(m.volume) >= 0.99 * total, f"shell split: largest piece holds {abs(m.volume) / total:.3f} of the volume"
    assert m.is_watertight, "shell mesh is not watertight"
    return m


def toe_cap_overhang_area(shell: trimesh.Trimesh, rocker=None, x_heel: float | None = None,
                          length: float | None = None) -> float:
    """mm2 of downward-facing shell surface steeper than 45 degrees from vertical (normal z below
    -sin 45), above footbed + 20 mm, inside the toe-cap x range (needs supports when printed
    sole-down). x_heel and length default to the shoe extent implied by the shell bounds
    (inset by clearance + wall); rocker defaults to a flat footbed at P.floor."""
    lo, hi = shell.bounds[:, 0]
    inset = P.clearance_g + P.wall_g
    x_heel = lo + inset if x_heel is None else x_heel
    length = (hi - lo - 2 * inset) if length is None else length
    c = shell.triangles_center
    fb = P.floor if rocker is None else footbed_z(c[:, 0], rocker)
    sel = ((shell.face_normals[:, 2] < -np.sin(np.radians(45.0)))
           & (c[:, 2] > fb + 20.0) & (c[:, 0] >= x_heel + P.toe_cap_f * length))
    return float(shell.area_faces[sel].sum())
