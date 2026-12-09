"""Grow the stand's head from the real Quest 3: the head fills the space a wearer's head takes.

Method: from a point inside the strap ring, cast rays in every direction and stop each at
the first headset surface (foam, strap ring, back pad, top strap). That star-shaped
surface is the head. Then:
  - rays that escape through gaps are filled in from their neighbours,
  - the face stops `lens_gap` short of the lenses (never touch the optics),
  - the back and sides pull in by `strap_slack` so the strap dial does the tightening,
  - the bottom is cut flat at `bottom_z` and the Droid post socket goes in from below.

Output: vr_stand_head.stl (watertight), placed with the socket at the origin.
Print: flat bottom on the bed, face forward. Phase 1 draft: shape only, thread is a bore.
"""
from pathlib import Path

import manifold3d as mf
import numpy as np
import trimesh
from scipy.ndimage import gaussian_filter

import quest3
import vr_stand as vs

HERE = Path(__file__).parent

# ============================================================
# PARAMETERS (mm, headset axes from quest3.py)
# ============================================================
centre = np.array([0.0, 15.0, 0.0])   # ray origin inside the strap ring, eye level
az_step, el_step = 2.0, 2.0          # degrees
ray_max = 150.0                      # hits further than this are gaps
lens_gap = 10.0                      # keep the face this far from the lenses
face_min_y = -86.0                   # face may not reach further forward than this
strap_slack = 4.0                    # pull back/sides in so the strap can tighten
side_max = 80.0                      # head half-width limit (strap arms sit at ~93)
bottom_z = -62.0                     # flat bottom, below the foam's lower edge
smooth_sigma = 1.6                   # grid cells
post_y = -5.0                        # where the post enters, headset y


def ray_grid(headset):
    az = np.radians(np.arange(0, 360, az_step))
    el = np.radians(np.arange(-88, 88.1, el_step))
    A, E = np.meshgrid(az, el)
    dirs = np.stack([np.cos(E) * np.sin(A), -np.cos(E) * np.cos(A), np.sin(E)], -1)  # az 0 = straight ahead (-Y)
    d = dirs.reshape(-1, 3)
    o = np.repeat(centre[None], len(d), 0)
    loc, idx, _ = headset.ray.intersects_location(o, d, multiple_hits=True)
    r = np.full(len(d), np.nan)
    dist = np.linalg.norm(loc - centre, axis=1)
    order = np.argsort(dist)
    for i, k in zip(idx[order], dist[order]):
        if np.isnan(r[i]):
            r[i] = k
    return A, E, dirs, r.reshape(A.shape)


def fill_and_smooth(r):
    r = np.where(r > ray_max, np.nan, r)
    for _ in range(200):                      # diffuse known values into the gaps
        if not np.isnan(r).any():
            break
        pad = np.pad(r, ((1, 1), (0, 0)), mode="edge")
        nb = np.stack([np.roll(r, 1, 1), np.roll(r, -1, 1), pad[:-2], pad[2:]])
        est = np.nanmean(nb, 0)
        r = np.where(np.isnan(r), est, r)
    wrap = np.concatenate([r[:, -6:], r, r[:, :6]], 1)
    return gaussian_filter(wrap, smooth_sigma, mode="nearest")[:, 6:-6]


def head_surface(headset):
    A, E, dirs, r = ray_grid(headset)
    r = fill_and_smooth(r)
    P = centre + dirs * r[..., None]
    x, y, z = P[..., 0], P[..., 1], P[..., 2]
    # strap slack: everything behind the face pulls toward the centre axis
    back = y > face_min_y + 30
    rho = np.hypot(x, y - centre[1])
    k = np.where(back, np.clip((rho - strap_slack) / np.maximum(rho, 1e-6), 0, 1), 1.0)
    x, y = x * k, centre[1] + (y - centre[1]) * k
    # side, face and bottom limits are cut later as booleans (clamping here folds the mesh)
    # rebuild as a closed mesh: lat-long grid + bottom and top poles
    ne, na = A.shape
    V = np.stack([x, y, z], -1).reshape(-1, 3)
    bottom = np.array([[x[0].mean(), y[0].mean(), z[0].min()]])
    top = np.array([[x[-1].mean(), y[-1].mean(), z[-1].max()]])
    V = np.vstack([V, bottom, top])
    ib, it = len(V) - 2, len(V) - 1
    F = []
    for i in range(ne - 1):
        for j in range(na):
            a, b = i * na + j, i * na + (j + 1) % na
            c, d = a + na, b + na
            F += [(a, c, b), (b, c, d)]
    for j in range(na):
        F.append((ib, j, (j + 1) % na))
        F.append((it, (ne - 1) * na + (j + 1) % na, (ne - 1) * na + j))
    m = trimesh.Trimesh(V, np.array(F), process=False)
    if m.volume < 0:          # grid winding depends on the ray order; make it outward
        m.invert()
    return m


def to_manifold(m):
    return mf.Manifold(mf.Mesh(vert_properties=m.vertices.astype(np.float32), tri_verts=m.faces.astype(np.uint32)))


def from_manifold(M):
    g = M.to_mesh()
    return trimesh.Trimesh(g.vert_properties[:, :3], g.tri_verts)


def build(headset=None):
    """Head in headset axes, and the transform that puts its socket on the post."""
    headset = quest3.load_headset() if headset is None else headset
    head = to_manifold(head_surface(headset))
    keep = mf.Manifold.cube((2 * side_max, 400, 400)).translate((-side_max, face_min_y, bottom_z))
    head = head ^ keep                      # side limit, lens gap, flat bottom
    sock = (mf.Manifold.cylinder(vs.thread_len + 1.5, (vs.thread_major_d + vs.thread_clear) / 2, circular_segments=96)
            .translate((0, post_y, bottom_z - 0.01)))
    cable = mf.Manifold.cylinder(400, vs.cable_d / 2, circular_segments=64).translate((0, post_y, bottom_z - 1))
    head = head - sock - cable
    # head frame -> stand frame: socket bottom on the post shoulder
    T = np.eye(4)
    T[:3, 3] = (0, -post_y, vs.shoulder_z - bottom_z)
    return from_manifold(head), T


if __name__ == "__main__":
    head, T = build()
    head_local = head.copy()
    head_local.apply_translation((0, -post_y, -bottom_z))   # socket at origin, bottom at z = 0
    head_local.export(HERE / "vr_stand_head.stl")
    e = head_local.extents
    print(f"vr_stand_head: {e[0]:.1f} x {e[1]:.1f} x {e[2]:.1f} mm, watertight={head_local.is_watertight}, "
          f"volume={head_local.volume / 1000:.0f} cm3")
