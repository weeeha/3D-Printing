"""Nick's sketch: a shelf-like cradle under the Quest 3, on top of the post.

The headset sits upright on it the way it sits on a face, strap hanging back. The tray
follows the real underside of the headset (taken from the Quest model, quest3.py),
wraps up the rounded bottom edge by `lip_h`, and a tongue rises into the nose gap so the
headset cannot slide sideways. Under the tray: a hub with the socket for the Droid post
thread (same interface as our own base, see vr_stand.py).

Method: cast rays straight up from below the headset on a grid. The first hit is the
underside height H(x, y). Tray top = H - clear, capped near the outer edge at
`lip_h` above the local lowest point, so the lip hugs the curve and stops.

Print: hub flat on the bed, tray up, tree supports under the tray wings only.
Run: python cradle.py -> vr_stand_cradle.stl
"""
from pathlib import Path

import manifold3d as mf
import numpy as np
import trimesh
from scipy.ndimage import binary_dilation, binary_opening, gaussian_filter, grey_erosion

import quest3
import vr_stand as vs

HERE = Path(__file__).parent

# ============================================================
# PARAMETERS (mm, headset axes from quest3.py: visor faces -Y, Z up)
# ============================================================
grid = 0.75              # mm ray spacing
y_back = -72.0           # tray stops at the foam's face edge (face opening behind it)
clear = 1.5              # mm gap between tray and headset
lip_h = 22.0             # mm the tray wraps up the bottom edge, above the local low point
lip_front = 7.0          # mm lower lip under the visor front: the three sensor pills start ~12 mm up
front_y = -112.0         # mm everything ahead of this is "front"
ledge = 14.0             # mm flat floor continues behind the foam edge, over the hub
lip_window = 60.0        # mm neighbourhood for "local low point"
rim = 4.0                # mm tray wall beyond the headset outline
floor_t = 5.0            # mm under the lowest point of the headset
nose_w = 50.0            # mm zone where the tongue may rise above the lip cap
nose_y = (-105.0, y_back)
tongue_max = 45.0        # mm tongue rises at most this far above the tray floor
hub_d = 66.0             # mm hub around the socket
hub_h = vs.thread_len + 5.0
post_y = -98.0           # mm post centre, under the front unit (headset centre of mass is near here)


def underside(headset):
    xs = np.arange(-110, 110 + grid, grid)
    ys = np.arange(-135, y_back + ledge + grid, grid)
    X, Y = np.meshgrid(xs, ys)
    o = np.stack([X.ravel(), Y.ravel(), np.full(X.size, -200.0)], 1)
    d = np.tile([0.0, 0.0, 1.0], (X.size, 1))
    loc, idx, _ = headset.ray.intersects_location(o, d, multiple_hits=False)
    H = np.full(X.size, np.nan)
    H[idx] = loc[:, 2]
    return X, Y, H.reshape(X.shape)


def tray_heights(X, Y, H):
    hit = ~np.isnan(H) & (Y <= y_back)
    hit = binary_opening(hit, iterations=2)
    H = np.where(hit, H, np.nan)
    Hf = np.where(hit, H, np.inf)
    win = int(lip_window / grid) | 1
    low = grey_erosion(np.where(hit, H, 1e3), size=(win, win))     # local lowest point
    cap = np.where(Y < front_y, low + lip_front, low + lip_h)
    nose = (np.abs(X) < nose_w / 2) & (Y > nose_y[0]) & (Y < nose_y[1])
    z0 = np.nanmin(H) - clear - floor_t
    cap = np.where(nose, z0 + floor_t + tongue_max, cap)
    T = np.minimum(Hf - clear, cap)
    # rim: a wall `rim` wide outside the outline, at the lip cap height
    ring = binary_dilation(hit, iterations=int(rim / grid)) & ~hit
    capr = grey_erosion(np.where(hit, cap, 1e3), size=(win, win))
    T = np.where(ring, capr, T)
    # back ledge: flat floor behind the foam edge, as wide as the tray at the foam edge
    edge_row = hit[np.argmin(np.abs(Y[:, 0] - y_back))]
    back = (Y > y_back) & edge_row[None, :]
    T = np.where(back & ~hit, z0 + floor_t, T)
    ring = ring & ~back
    mask = hit | ring | back
    # soften, but never upward into the headset
    Ts = gaussian_filter(np.where(mask, T, z0), 1.2)
    T = np.where(mask, np.minimum(Ts, np.where(hit, Hf - clear, np.inf)), np.nan)
    return T, mask, z0


def heightfield_solid(X, Y, T, mask, z0):
    """Watertight solid: top = T on cells whose 4 corners are in mask, flat bottom at z0."""
    ny, nx = T.shape
    cell = mask[:-1, :-1] & mask[1:, :-1] & mask[:-1, 1:] & mask[1:, 1:]
    nid = lambda i, j: i * nx + j
    top = np.stack([X.ravel(), Y.ravel(), np.nan_to_num(T, nan=z0).ravel()], 1)
    bot = np.stack([X.ravel(), Y.ravel(), np.full(X.size, z0)], 1)
    V = np.vstack([top, bot])
    nb = X.size
    F = []
    ii, jj = np.nonzero(cell)
    for i, j in zip(ii, jj):
        a, b, c, d = nid(i, j), nid(i, j + 1), nid(i + 1, j), nid(i + 1, j + 1)
        F += [(a, b, d), (a, d, c), (a + nb, d + nb, b + nb), (a + nb, c + nb, d + nb)]
    padded = np.pad(cell, 1)
    # walls on cell edges between a filled and an empty cell
    for i, j in zip(ii, jj):
        pi, pj = i + 1, j + 1
        if not padded[pi - 1, pj]:   # edge along y = i (bottom row of cell), nodes (i,j)-(i,j+1)
            p, q = nid(i, j), nid(i, j + 1)
            F += [(p, p + nb, q + nb), (p, q + nb, q)]
        if not padded[pi + 1, pj]:
            p, q = nid(i + 1, j + 1), nid(i + 1, j)
            F += [(p, p + nb, q + nb), (p, q + nb, q)]
        if not padded[pi, pj - 1]:
            p, q = nid(i + 1, j), nid(i, j)
            F += [(p, p + nb, q + nb), (p, q + nb, q)]
        if not padded[pi, pj + 1]:
            p, q = nid(i, j + 1), nid(i + 1, j + 1)
            F += [(p, p + nb, q + nb), (p, q + nb, q)]
    m = trimesh.Trimesh(V, np.array(F), process=False)
    m.remove_unreferenced_vertices()
    if m.volume < 0:
        m.invert()
    return m


def to_manifold(m):
    return mf.Manifold(mf.Mesh(vert_properties=m.vertices.astype(np.float32), tri_verts=m.faces.astype(np.uint32)))


def from_manifold(M):
    g = M.to_mesh()
    return trimesh.Trimesh(g.vert_properties[:, :3], g.tri_verts)


def build(headset=None):
    """Cradle in headset axes, and the transform that puts its socket on the post shoulder."""
    headset = quest3.load_headset() if headset is None else headset
    X, Y, H = underside(headset)
    T, mask, z0 = tray_heights(X, Y, H)
    tray = to_manifold(heightfield_solid(X, Y, T, mask, z0))
    if tray.status() != mf.Error.NoError:
        raise RuntimeError(f"tray mesh not manifold: {tray.status()}")
    zb = z0 - hub_h
    hub = mf.Manifold.cylinder(hub_h + 2, hub_d / 2, circular_segments=96).translate((0, post_y, zb))
    sock = mf.Manifold.cylinder(vs.thread_len + 1.5, (vs.thread_major_d + vs.thread_clear) / 2,
                                circular_segments=96).translate((0, post_y, zb - 0.01))
    cradle = (tray + hub) - sock
    T4 = np.eye(4)
    T4[:3, 3] = (0, -post_y, vs.shoulder_z - zb)
    return from_manifold(cradle), T4


if __name__ == "__main__":
    c, T4 = build()
    local = c.copy()
    local.apply_translation(-local.bounds[0] * [0, 0, 1])
    local.export(HERE / "vr_stand_cradle.stl")
    e = local.extents
    print(f"vr_stand_cradle: {e[0]:.1f} x {e[1]:.1f} x {e[2]:.1f} mm, watertight={local.is_watertight}, "
          f"volume={local.volume / 1000:.0f} cm3")
