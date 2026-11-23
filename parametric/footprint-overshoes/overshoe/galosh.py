"""The assembled galosh: shell + reversed-steps track, the keyed toe insert and the test corner.

Frame: z=0 is the floor underside, the track's ground face is at z=-P.relief, x is the union
frame (heels aligned), y is mirrored for "left".

Toe insert. The shell is built round the union of the shoes, so a shorter shoe leaves a gap in the
toe cap. The insert is the cavity (inside the shell's inner skin) minus the shorter shoe dilated by
P.clearance_g, over the toe region only, with a dovetail key on its underside. The matching slot is
cut into the floor under the toe cap by build_galosh.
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

from .mesh_ops import difference, outer_outline, union
from .params import P
from .shapes.reversed import reversed_track
from .shell import RAMP_LEN, ShellVolume, Side, build_shell, shell_volume
from .shoe import Shoe, heel_shift, union_occupancy
from .track import TrackShape, build_track

log = logging.getLogger(__name__)

KEY_W = 10.0              # dovetail width at the neck (where it meets the insert), mm
KEY_DEPTH = 4.0           # mm below the footbed
KEY_FLANK = 60.0          # degrees from horizontal; the key widens downward, so TPU can't pull out
KEY_CLEAR = 0.3           # per side, between key and slot
KEY_MIN_LEN = 6.0         # a shorter key holds nothing: refuse
KEY_BURY = 3.0            # the key runs this far up into the insert body so the union is clean
INSERT_CLEAR = 0.5       # mm, between the insert and every wall, floor and lip of the cavity
SLOT_BEHIND_CAP = 10.0    # the slot runs at least this far behind the toe-cap start, so the key slides in
SLIDE_CLEAR = 1.0         # and far enough that the insert's front face stops this far behind the cap ramp, so it lifts out
TOE_BACK = 5.0            # the insert reaches this far behind the shoe's toe tip
MIN_FLOOR = 3.0           # floor that must remain under the slot
SIMPLIFY_MARGIN = 0.35    # mm, track clip inset: the track body is simplified by 0.3 mm after clipping
NEEDS_INSERT = P.clearance_g + 1.0


@dataclass
class ToeProbe:
    gap: float        # mm, x-distance from the shoe's toe tip to the cavity's inner toe wall at mid-height
    tip_x: float      # x of the shoe's toe-tip surface
    y: float          # y of the probe line (mean y of the tip voxels)
    z_mid: float      # mid-height of the cavity at the tip
    wall_low_x: float  # x of the inner toe wall just above the footbed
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
    return ToeProbe(_wall_x(v, x_tip, y, z_mid) - x_tip, x_tip, y, z_mid,
                    _wall_x(v, x_tip, y, float(v.footbed[i_tip]) + 3.0), occ)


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


def _needy(shoes: list[Shoe], side: Side, pitch: float, v: ShellVolume) -> list[tuple[Shoe, ToeProbe]]:
    if len(shoes) < 2:
        return []
    out = []
    for s in shoes:
        pr = toe_probe(shoes, side, s, pitch, v)
        if pr.gap > NEEDS_INSERT:
            out.append((s, pr))
    return out


# ---- the dovetail ---------------------------------------------------------------------

def _dovetail(x0: float, x1: float, y: float, z_neck: float, grow: float, top: float) -> trimesh.Trimesh:
    """Convex prism along x: narrow (KEY_W + 2*grow wide) at z_neck, widening downward at 60 degrees
    to KEY_DEPTH + grow below it, running `top` up from the neck at neck width."""
    t = 1.0 / np.tan(np.radians(KEY_FLANK))
    hw = KEY_W / 2 + grow / np.sin(np.radians(KEY_FLANK))     # perpendicular offset -> horizontal
    d = KEY_DEPTH + grow
    zb = z_neck - d
    trap = [(y - hw - d * t, zb), (y + hw + d * t, zb), (y + hw, z_neck), (y - hw, z_neck)]
    out = trimesh.convex.convex_hull(np.array([(x, py, pz) for x in (x0, x1) for py, pz in trap]))
    if top > 0:
        blk = [(y - hw, z_neck), (y + hw, z_neck), (y - hw, z_neck + top), (y + hw, z_neck + top)]
        out = union(out, trimesh.convex.convex_hull(np.array([(x, py, pz) for x in (x0, x1) for py, pz in blk])))
    return out


@dataclass
class KeyPlan:
    x0: float
    x1: float
    y: float
    z_neck: float
    front: float = 0.0       # x of the insert's front face (about the inner toe wall)


def _key_plan(v: ShellVolume, pr: ToeProbe) -> KeyPlan:
    x0 = pr.tip_x + P.clearance_g + 1.0
    x1 = pr.wall_low_x - 2.0
    if x1 - x0 < KEY_MIN_LEN:
        raise ValueError(f"toe gap {pr.gap:.1f} mm leaves a {x1 - x0:.1f} mm key, under {KEY_MIN_LEN} mm")
    cols = np.nonzero((v.origin[0] + np.arange(len(v.footbed)) * v.pitch >= x0 - v.pitch)
                      & (v.origin[0] + np.arange(len(v.footbed)) * v.pitch <= x1 + v.pitch))[0]
    z_neck = float(v.footbed[cols].max())
    if z_neck - (KEY_DEPTH + KEY_CLEAR) < MIN_FLOOR:
        raise ValueError(f"slot would leave {z_neck - KEY_DEPTH - KEY_CLEAR:.1f} mm of floor, under {MIN_FLOOR}")
    return KeyPlan(x0, x1, pr.y, z_neck, pr.wall_low_x)


def _plans(shoes: list[Shoe], side: Side, pitch: float, v: ShellVolume):
    return [(s, pr, _key_plan(v, pr)) for s, pr in _needy(shoes, side, pitch, v)]


def toe_key(shoes: list[Shoe], side: Side, for_shoe: Shoe, pitch: float = P.pitch) -> trimesh.Trimesh | None:
    """The dovetail on its own (neck to bottom, 4 mm), or None when for_shoe needs no insert."""
    v = shell_volume(shoes, side, pitch)
    pr = toe_probe(shoes, side, for_shoe, pitch, v)
    if pr.gap <= NEEDS_INSERT:
        return None
    k = _key_plan(v, pr)
    return _dovetail(k.x0, k.x1, k.y, k.z_neck, 0.0, 0.0)


def toe_slot(shoes: list[Shoe], side: Side, pitch: float = P.pitch) -> trimesh.Trimesh | None:
    """The cutter for the slot in the toe-cap floor (key + KEY_CLEAR per side), the union of the
    slots of every shoe that needs an insert; None when none does."""
    v = shell_volume(shoes, side, pitch)
    return _slot(_plans(shoes, side, pitch, v), v.x_cap)


def slide_travel(k: KeyPlan, x_cap: float) -> float:
    """How far (mm, rearward) the insert slides: at least until its rear key end is SLOT_BEHIND_CAP
    behind the toe-cap start, and until its front face is SLIDE_CLEAR behind where the cap's ramp
    starts, so that it can then be lifted out through the open top."""
    return max(k.front - (x_cap - RAMP_LEN - SLIDE_CLEAR), k.x0 - (x_cap - SLOT_BEHIND_CAP), 0.0)


def _slot(plans, x_cap: float) -> trimesh.Trimesh | None:
    # the slot runs rearward the whole slide: where the footbed falls below the slot bottom it cuts
    # nothing, so the key slides out of it there
    cutters = [_dovetail(k.x0 - slide_travel(k, x_cap) - KEY_CLEAR, k.x1 + KEY_CLEAR, k.y, k.z_neck,
                         KEY_CLEAR, 1.0) for _, _, k in plans]
    if not cutters:
        return None
    out = cutters[0]
    for c in cutters[1:]:
        out = union(out, c)
    return out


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
    """Cavity minus for_shoe dilated by clearance, over the toe cap, plus the dovetail key.
    None when the toe gap is at most clearance + 1 mm."""
    v = shell_volume(shoes, side, pitch)
    pr = toe_probe(shoes, side, for_shoe, pitch, v)
    if pr.gap <= NEEDS_INSERT:
        return None
    k = _key_plan(v, pr)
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
    key = _dovetail(k.x0, k.x1, k.y, k.z_neck, 0.0, KEY_BURY)
    out = union(insert, key)
    assert out.is_watertight and out.volume > 0, "toe insert is not watertight"
    return out


# ---- the galosh ---------------------------------------------------------------------------

def build_galosh(shoes: list[Shoe], side: Side, track: TrackShape | None = None,
                 pitch: float = P.pitch) -> trimesh.Trimesh:
    """union(shell, track), with the toe-insert slot cut when any shoe needs an insert.

    Default track: the first (Chelsea) shoe's outline, reversed. Its outline is moved into the union
    frame by its heel_shift; reversed_track turns and mirrors it itself and works in a frame centred
    on its bbox, so the clip outline and the finished track move by that centre."""
    v = shell_volume(shoes, side, pitch)
    shell = build_shell(shoes, side, pitch)
    slot = _slot(_plans(shoes, side, pitch, v), v.x_cap) if len(shoes) > 1 else None
    if slot is not None:
        shell = difference(shell, slot)
        assert shell.is_watertight and len(shell.split(only_watertight=False)) == 1, "slot split the shell"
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
