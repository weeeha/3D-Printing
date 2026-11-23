"""The assembled galosh: shell + reversed-steps track, the keyed toe insert and the test corner.

Frame: z=0 is the floor underside, the track's ground face is at z=-P.relief, x is the union
frame (heels aligned), y is mirrored for "left".

Toe insert. The shell is built round the union of the shoes, so a shorter shoe leaves a gap in the
toe cap. The insert is the cavity (inside the shell's inner skin) minus the shorter shoe dilated by
P.clearance_g, over the toe region only, with INSERT_CLEAR to every cavity wall. It has no key: the
closed toe cap holds it on every side but the rear and the shoe's toe closes the rear, so it can
only come out when the shoe is out. It goes in from above, behind the cap, and slides forward.
"""
from __future__ import annotations

import logging
import warnings
from dataclasses import dataclass

import numpy as np
import trimesh
from scipy import ndimage
from shapely import affinity
from skimage import measure

from .mesh_ops import outer_outline, union
from .params import P
from .shapes.reversed import reversed_track
from .shell import RAMP_LEN, ShellVolume, Side, build_shell, shell_volume
from .shoe import Shoe, heel_shift, union_occupancy
from .track import TrackShape, build_track

log = logging.getLogger(__name__)

INSERT_CLEAR = 0.5       # mm, between the insert and every wall, floor and lip of the cavity
REAR_BEHIND_CAP = 10.0    # when it goes in, the insert's rear face starts at least this far behind the toe-cap start
SLIDE_CLEAR = 1.0         # and its front face this far behind where the cap's ramp starts, so it lifts in from above
TOE_BACK = 5.0            # the insert reaches this far behind the shoe's toe tip
SIMPLIFY_MARGIN = 0.35    # mm, track clip inset: the track body is simplified by 0.3 mm after clipping
NEEDS_INSERT = P.clearance_g + 1.0


@dataclass
class ToeProbe:
    gap: float        # mm, x-distance from the shoe's toe tip to the cavity's inner toe wall at mid-height
    tip_x: float      # x of the shoe's toe-tip surface
    y: float          # y of the probe line (mean y of the tip voxels)
    z_mid: float      # mid-height of the cavity at the tip
    shoe_occ: np.ndarray    # the shoe on the shell grid (bool)


def _index_of(shoes: list[Shoe], shoe: Shoe) -> int:
    for i, s in enumerate(shoes):
        if s is shoe:
            return i
    raise ValueError("for_shoe is not one of the shoes")


def _place(v: ShellVolume, shoes: list[Shoe], shoe: Shoe, side: Side) -> np.ndarray:
    """`shoe` lifted and heel-aligned, mirrored for "left", as bool voxels on v's grid."""
    p = v.pitch
    dx = heel_shift(shoes)[_index_of(shoes, shoe)]
    _, lo = union_occupancy(shoes)
    k0 = int(round((lo[2] + P.floor) / p))
    occ = shoe.occ
    ox, oy, oz = shoe.origin[0] + dx, shoe.origin[1], shoe.origin[2]
    if side == "left":
        occ = occ[:, ::-1, :]
        oy = -(oy + (occ.shape[1] - 1) * p)
    i0 = int(round((ox - v.origin[0]) / p))
    j0 = int(round((oy - v.origin[1]) / p))
    k1 = k0 + int(round((oz - lo[2]) / p))
    out = np.zeros(v.shell.shape, bool)
    out[i0:i0 + occ.shape[0], j0:j0 + occ.shape[1], k1:k1 + occ.shape[2]] = occ
    return out


def toe_probe(shoes: list[Shoe], side: Side, for_shoe: Shoe, pitch: float = P.pitch,
              v: ShellVolume | None = None) -> ToeProbe:
    """Measure the toe gap for `for_shoe`: x from its toe tip to the inner toe wall of the cavity
    at mid-height of the toe cap, on the line through the tip."""
    v = v or shell_volume(shoes, side, pitch)
    p = v.pitch
    occ = _place(v, shoes, for_shoe, side)
    xi = np.nonzero(occ.any(axis=(1, 2)))[0]
    i_tip = int(xi.max())
    x_tip = float(v.origin[0] + i_tip * p + p / 2)           # surface halfway to the empty neighbour
    js = np.nonzero(occ[i_tip].any(axis=1))[0]
    y = float(v.origin[1] + js.mean() * p)
    # mid-height of the toe cap: the middle of the cavity column 2 mm behind the union's own toe tip
    # (the longest shoe sets the cap; a shorter shoe's tip may be lower or higher than that)
    zs = v.z_centres
    ux = np.nonzero(v.shoe.any(axis=(1, 2)))[0]
    i_u = int(ux.max()) - int(round(2.0 / p))
    uy = float(v.origin[1] + np.nonzero(v.shoe[i_u].any(axis=1))[0].mean() * p)
    fb = float(v.footbed[i_u])
    col = np.array([[v.origin[0] + i_u * p, uy, z] for z in zs])
    ok = (v.sd_at(col) <= P.clearance_g) & (zs > fb)
    if not ok.any():
        raise ValueError("no cavity at the toe tip")
    z_mid = float((zs[ok].min() + zs[ok].max()) / 2)
    return ToeProbe(_wall_x(v, x_tip, y, z_mid) - x_tip, x_tip, y, z_mid, occ)


def _wall_x(v: ShellVolume, x0: float, y: float, z: float) -> float:
    """First x ahead of x0 on the line (y, z) where the signed distance crosses P.clearance_g."""
    xs = np.arange(x0, x0 + 80.0, 0.1)
    sd = v.sd_at(np.stack([xs, np.full_like(xs, y), np.full_like(xs, z)], axis=1))
    out = np.nonzero(sd > P.clearance_g)[0]
    if len(out) == 0:
        raise ValueError("toe wall not found")
    return float(xs[out[0]])


def toe_gap(shoes: list[Shoe], side: Side, for_shoe: Shoe, pitch: float = P.pitch) -> float:
    return toe_probe(shoes, side, for_shoe, pitch).gap


def slide_travel(insert: trimesh.Trimesh, x_cap: float) -> float:
    """How far (mm, rearward) from its seat the insert starts when it is put in: its rear face at
    least REAR_BEHIND_CAP behind the toe-cap start and its front face SLIDE_CLEAR behind where the
    cap's ramp starts (the point from which it can be lifted out through the open top)."""
    return max(insert.bounds[1][0] - (x_cap - RAMP_LEN - SLIDE_CLEAR),
               insert.bounds[0][0] - (x_cap - REAR_BEHIND_CAP), 0.0)


# ---- the insert -------------------------------------------------------------------------

def _mesh_voxels(vol: np.ndarray, v: ShellVolume) -> trimesh.Trimesh:
    p = v.pitch
    padded = np.pad(vol, 1)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", DeprecationWarning)
        verts, faces, _, _ = measure.marching_cubes(padded.astype(np.float32), 0.5, spacing=(p, p, p),
                                                    allow_degenerate=False)
    verts = verts - p + v.origin
    verts[:, 2] += p / 2
    m = trimesh.Trimesh(verts, faces, process=True)
    trimesh.smoothing.filter_taubin(m, iterations=3)
    m.fix_normals()
    return m


def build_toe_insert(shoes: list[Shoe], side: Side, for_shoe: Shoe, pitch: float = P.pitch) -> trimesh.Trimesh | None:
    """Cavity minus for_shoe dilated by clearance, over the toe cap, with INSERT_CLEAR to the cavity
    walls. None when the toe gap is at most clearance + 1 mm."""
    v = shell_volume(shoes, side, pitch)
    pr = toe_probe(shoes, side, for_shoe, pitch, v)
    if pr.gap <= NEEDS_INSERT:
        return None
    p = v.pitch
    nx = v.shell.shape[0]
    xs = v.origin[0] + np.arange(nx) * p
    zc = v.z_centres
    cavity = (v.sd <= P.clearance_g) & ~v.shell & (zc[None, None, :] > v.footbed[:, None, None])
    cavity &= (xs >= max(pr.tip_x - TOE_BACK, v.x_cap))[:, None, None]
    near = ndimage.distance_transform_edt(~pr.shoe_occ, sampling=p) - p / 2 <= P.clearance_g
    # INSERT_CLEAR to every wall, the floor, the roof and the lip: voxel centres at least
    # INSERT_CLEAR + p from any shell voxel centre (the surfaces sit p/2 beyond each centre)
    away = ndimage.distance_transform_edt(~v.shell, sampling=p) >= INSERT_CLEAR + p
    body = cavity & ~near & away
    lab, n = ndimage.label(body)
    if n > 1:
        sizes = ndimage.sum(body, lab, range(1, n + 1))
        body = lab == (int(np.argmax(sizes)) + 1)
        log.info("toe insert: dropped %d thin pieces", n - 1)
    insert = _mesh_voxels(body, v)
    assert insert.is_watertight and insert.volume > 0, "toe insert is not watertight"
    return insert


# ---- the galosh ---------------------------------------------------------------------------

def build_galosh(shoes: list[Shoe], side: Side, track: TrackShape | None = None,
                 pitch: float = P.pitch) -> trimesh.Trimesh:
    """union(shell, track).

    Default track: the first (Chelsea) shoe's outline, reversed. Its outline is moved into the union
    frame by its heel_shift; reversed_track turns and mirrors it itself and works in a frame centred
    on its bbox, so the clip outline and the finished track move by that centre."""
    shell = build_shell(shoes, side, pitch)
    outer = outer_outline(shell)
    if track is not None:
        body = build_track(track, outer)
    else:
        sole = affinity.translate(shoes[0].outline, heel_shift(shoes)[0], 0.0)
        minx, miny, maxx, maxy = sole.bounds
        cx, cy = (minx + maxx) / 2, (miny + maxy) / 2 * (1 if side == "right" else -1)
        clip = affinity.translate(outer, -cx, -cy)
        # reversed_track simplifies its body by up to 0.3 mm after clipping: keep that inside the outline
        shape = reversed_track(sole, side, sole_outer=clip.buffer(-SIMPLIFY_MARGIN, join_style=1))
        body = build_track(shape, clip)
        body.apply_translation([cx, cy, 0.0])
    g = union(shell, body)
    assert g.is_watertight and g.volume > 0, "galosh union is not watertight"
    return g


def build_test_corner(galosh: trimesh.Trimesh, length: float = 70.0) -> trimesh.Trimesh:
    """The rear `length` mm of the galosh (heel cup, cord hole, lip, a track patch), full width
    and height. Prints sole down; the cord hole sits 0.14 of a shoe length (about 40 mm) from the
    heel, so 70 mm holds it."""
    lo = galosh.bounds[0]
    hi = galosh.bounds[1]
    box = trimesh.creation.box(extents=[length, hi[1] - lo[1] + 20.0, 140.0])
    box.apply_translation([lo[0] + length / 2, (lo[1] + hi[1]) / 2, 50.0])     # z from -20 to 120
    out = trimesh.boolean.intersection([galosh, box], engine="manifold")
    assert out.is_watertight and out.volume > 0, "test corner is not watertight"
    return out
