"""Concrete look as a texture instead of geometry.

make_concrete() paints a tileable cast-concrete image (soft mottling, fine grit,
small soft pores). export_glb() writes the assembled tower as a GLB with box-
projected UVs, so the texture wraps every face at true scale, and each block's
concrete grey from parts.json as a tint.
"""
import numpy as np
import trimesh
from PIL import Image

from block_tower import CONCRETE, to_trimesh


def _fbm(n, rng, octaves=((4, 0.35), (14, 0.35), (60, 0.45), (220, 0.6))):
    """Tileable noise: white noise band-passed in Fourier space."""
    fx = np.fft.fftfreq(n)[:, None] * n
    fy = np.fft.fftfreq(n)[None, :] * n
    f = np.sqrt(fx ** 2 + fy ** 2)
    out = np.zeros((n, n))
    for freq, amp in octaves:
        spec = np.fft.fft2(rng.normal(size=(n, n))) * np.exp(-((f - freq) / (freq * 0.6)) ** 2)
        layer = np.real(np.fft.ifft2(spec))
        out += amp * layer / (layer.std() + 1e-9)
    return out


def make_concrete(n=1024, seed=3):
    rng = np.random.default_rng(seed)
    v = _fbm(n, rng)
    v = 0.5 + 0.07 * v / v.std()                      # gentle mottling and grit
    yy, xx = np.mgrid[0:n, 0:n]
    for _ in range(int(n * n / 2600)):               # small soft pores
        cx, cy = rng.uniform(0, n, 2)
        r = rng.uniform(1.5, 4.5)
        dx = (xx[:1, :] - cx + n / 2) % n - n / 2     # wrap so it still tiles
        dy = (yy[:, :1] - cy + n / 2) % n - n / 2
        x0, x1 = int(cx - 3 * r), int(cx + 3 * r) + 1
        y0, y1 = int(cy - 3 * r), int(cy + 3 * r) + 1
        ix = np.arange(x0, x1) % n
        iy = np.arange(y0, y1) % n
        d2 = (dy[iy] ** 2 + dx[:, ix] ** 2) / r ** 2
        v[np.ix_(iy, ix)] -= rng.uniform(0.08, 0.18) * np.exp(-d2 * 1.6)
    # near-white so the per-block grey tint sets the colour; texture only modulates it
    g = np.clip((v - v.mean()) * 255 * 0.9 + 228, 0, 255).astype(np.uint8)
    return Image.fromarray(g, "L").convert("RGB")


def box_uv(tm, tile_mm=60.0):
    """Unmerge faces and project each one along its dominant axis."""
    tm = tm.copy()
    tm.unmerge_vertices()
    fn = tm.face_normals
    ax = np.abs(fn).argmax(axis=1)
    uv = np.zeros((len(tm.vertices), 2))
    for a, (i, j) in enumerate(((1, 2), (0, 2), (0, 1))):
        vi = tm.faces[ax == a].ravel()
        uv[vi] = tm.vertices[vi][:, [i, j]] / tile_mm
    return tm, uv


def export_glb(parts, meta, path, tex_path=None):
    img = make_concrete()
    if tex_path:
        img.save(tex_path)
    scene = trimesh.Scene()
    for (p, m), info in zip(parts, meta):
        tm, uv = box_uv(to_trimesh(m))
        tint = CONCRETE[info["colour"]].lstrip("#")
        rgba = [int(tint[k:k + 2], 16) for k in (0, 2, 4)] + [255]
        mat = trimesh.visual.material.PBRMaterial(baseColorTexture=img, baseColorFactor=rgba,
                                                  roughnessFactor=0.95, metallicFactor=0.0)
        tm.visual = trimesh.visual.TextureVisuals(uv=uv, material=mat)
        scene.add_geometry(tm, node_name=info["name"])
    scene.export(path)
