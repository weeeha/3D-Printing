"""Quick shaded preview renderer (orthographic point-splat z-buffer, no GL needed)."""
import numpy as np
import trimesh
from PIL import Image


def _samples(m):
    v, f, n = m.vertices, m.faces, m.vertex_normals
    tri, ntri = v[f], n[f]
    pts = [v, tri.mean(1)]
    nrm = [n, ntri.mean(1)]
    for a, b in ((0, 1), (1, 2), (2, 0)):
        pts.append((tri[:, a] + tri[:, b]) / 2)
        nrm.append((ntri[:, a] + ntri[:, b]) / 2)
    for w in ((4, 1, 1), (1, 4, 1), (1, 1, 4)):
        w = np.array(w, float) / 6
        pts.append(np.einsum('k,nkd->nd', w, tri))
        nrm.append(np.einsum('k,nkd->nd', w, ntri))
    P, N = np.concatenate(pts), np.concatenate(nrm)
    N /= np.linalg.norm(N, axis=1, keepdims=True) + 1e-9
    return P, N


def render(items, R, px=0.2, size=None, bg=(246, 243, 236), margin=4.0):
    """items: list of (trimesh, rgb). R: 3x3 view rotation (camera looks along -Z')."""
    allP, allN, allC = [], [], []
    for m, col in items:
        P, N = _samples(m)
        allP.append(P @ R.T); allN.append(N @ R.T)
        allC.append(np.tile(np.asarray(col, float), (len(P), 1)))
    P, N, C = map(np.concatenate, (allP, allN, allC))
    lo, hi = P.min(0) - margin, P.max(0) + margin
    W = int((hi[0] - lo[0]) / px) + 1
    H = int((hi[1] - lo[1]) / px) + 1
    ix = ((P[:, 0] - lo[0]) / px).astype(np.int64)
    iy = (H - 1 - (P[:, 1] - lo[1]) / px).astype(np.int64)
    zbuf = np.full(H * W, -np.inf)
    idx = iy * W + ix
    order = np.argsort(P[:, 2])          # far to near, last write wins
    img = np.zeros((H * W, 3))
    zbuf[idx[order]] = P[order, 2]
    light = np.array([-0.45, 0.6, 0.66]); light /= np.linalg.norm(light)
    half = light + np.array([0, 0, 1.0]); half /= np.linalg.norm(half)
    diff = np.clip(N @ light, 0, 1)
    spec = np.clip(N @ half, 0, 1) ** 40
    rim = (1 - np.abs(N[:, 2])) ** 3
    shade = C / 255 * (0.32 + 0.72 * diff[:, None]) + 0.18 * spec[:, None] - 0.12 * rim[:, None]
    img[idx[order]] = shade[order]
    filled = np.isfinite(zbuf).reshape(H, W)
    img = img.reshape(H, W, 3)
    # close pinholes
    for _ in range(2):
        holes = ~filled
        nb = np.zeros_like(img); cnt = np.zeros((H, W))
        for dy, dx in ((0, 1), (0, -1), (1, 0), (-1, 0)):
            s = np.roll(np.roll(filled, dy, 0), dx, 1)
            nb += np.roll(np.roll(img, dy, 0), dx, 1) * s[..., None]; cnt += s
        fix = holes & (cnt >= 3)
        img[fix] = nb[fix] / cnt[fix][:, None]; filled = filled | fix
    out = np.where(filled[..., None], np.clip(img, 0, 1) * 255, np.array(bg, float))
    im = Image.fromarray(out.astype(np.uint8))
    return im


def view(az=-30, el=15):
    """Camera rotation: azimuth around Z (0 = looking at the figure's face from -Y), elevation."""
    a, e = np.radians(az), np.radians(el)
    Rz = np.array([[np.cos(a), -np.sin(a), 0], [np.sin(a), np.cos(a), 0], [0, 0, 1]])
    # map world so camera looks from -Y: x right, z up, -y toward viewer
    base = np.array([[1, 0, 0], [0, 0, 1], [0, -1, 0]])
    Rx = np.array([[1, 0, 0], [0, np.cos(e), -np.sin(e)], [0, np.sin(e), np.cos(e)]])
    return Rx @ base @ Rz
