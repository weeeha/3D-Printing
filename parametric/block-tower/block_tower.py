"""Block-stack tower: every block is its own printable part.

Layout is traced from Nick's drawing in drawing pixels (x right, y down, image
616 x 610). Each block is (name, x0, y0, x1, y1, shape). Heights are re-snapped
so every block sits exactly on the block(s) below it, then scaled to mm.

Usage:
    python block_tower.py --style relief  --out build/relief
    python block_tower.py --style cubic   --edges round --wobble 0.6 --out build/x
"""
import argparse
import json
import math
import os

import numpy as np
import trimesh
import manifold3d as m3d

# --------------------------------------------------------------------------
# Traced layout (drawing px). shape: box | soft (rounded profile, e.g. cushions)
# Order does not matter; stacking is solved from heights.
# --------------------------------------------------------------------------
BLOCKS = [
    # ground floor
    ("base_slab",      114, 565, 400, 588, "box"),
    ("base_slab_2",    134, 539, 379, 565, "box"),
    ("pad",            152, 526, 227, 539, "box"),
    ("cushion",        164, 505, 221, 526, "soft"),
    ("nebraska",       331, 505, 340, 539, "box"),   # the tiny load-bearing one
    ("thin_slab",      157, 490, 354, 505, "box"),
    ("main_block",     145, 426, 365, 490, "box"),
    # middle
    ("left_tower",     136, 281, 247, 426, "box"),
    ("right_lower",    254, 381, 369, 426, "box"),
    ("right_mid",      254, 335, 369, 381, "box"),
    # left top
    ("left_cushion",   142, 262, 238, 281, "soft"),
    ("lt_block",       147, 237, 166, 262, "box"),
    ("lt_plate",       143, 227, 184, 237, "box"),
    ("lt_post_a",      153, 207, 159, 227, "box"),
    ("lt_post_b",      166, 212, 172, 227, "soft"),
    ("lt_nub",         139, 215, 147, 227, "box"),
    ("lt_plate_2",     144, 199, 176, 207, "box"),
    ("lt_needle",      151, 147, 156, 199, "box"),
    ("lt_cube_a",      162, 186, 173, 199, "soft"),
    ("lt_cube_b",      162, 173, 173, 186, "soft"),
    ("lt_bump",        179, 243, 193, 262, "soft"),
    ("lt_bump_post",   185, 223, 192, 243, "box"),
    ("lc_block",       200, 235, 237, 262, "box"),
    ("lc_tall",        203, 178, 232, 235, "box"),
    ("lc_post_a",      210, 157, 216, 178, "box"),
    ("lc_cap_a",       202, 150, 219, 157, "box"),
    ("lc_post_b",      221, 144, 229, 178, "box"),
    ("lc_head",        215, 132, 234, 144, "soft"),
    ("lc_ear_a",       215, 118, 224, 132, "soft"),
    ("lc_ear_b",       227, 118, 237, 132, "soft"),
    # right top, on right_mid
    ("rm_mini_base",   257, 322, 275, 335, "box"),
    ("rm_mini_nub",    255, 313, 262, 322, "box"),
    ("rm_mini_post",   263, 293, 269, 322, "box"),
    ("rm_mini_cap",    259, 285, 273, 293, "box"),
    ("rm_mini_tip",    263, 277, 267, 285, "box"),
    ("rt_tall_l",      282, 263, 309, 335, "box"),
    ("rt_tall_l_nub",  301, 250, 314, 263, "soft"),
    ("rt_post_l",      288, 233, 298, 263, "box"),
    ("rt_block_l",     279, 211, 304, 233, "soft"),
    ("rt_tall_r",      321, 244, 352, 335, "box"),
    ("rt_block_r",     327, 222, 345, 244, "soft"),
    ("rt_nub_r",       331, 209, 343, 222, "box"),
    ("rt_plate",       272, 194, 352, 209, "box"),
    ("rp_left_block",  269, 181, 283, 194, "soft"),
    ("rp_left_post",   273, 162, 283, 181, "box"),
    ("rp_left_cap",    270, 153, 285, 162, "soft"),
    ("rp_big",         292, 143, 333, 194, "box"),
    ("rp_right_block", 342, 167, 358, 194, "box"),
    ("rp_right_post",  347, 148, 353, 167, "box"),
    ("rp_head_l",      291, 129, 313, 143, "soft"),
    ("rp_head_m",      313, 131, 318, 143, "box"),
    ("rp_head_r",      318, 129, 339, 143, "soft"),
    ("rp_top_plate",   302, 117, 331, 129, "box"),
    ("rp_pin_a",       303,  97, 309, 117, "box"),
    ("rp_pin_b",       314, 103, 319, 117, "box"),
    ("rp_pin_c",       323, 102, 329, 117, "box"),
    # far right mini tower on right_mid
    ("fr_block",       360, 310, 378, 335, "soft"),
    ("fr_post",        363, 292, 371, 310, "box"),
    ("fr_plate",       357, 280, 378, 292, "box"),
    ("fr_ear_a",       360, 268, 366, 280, "box"),
    ("fr_ear_b",       372, 268, 377, 280, "box"),
]

GROUND_Y = 588


def solve_stack(blocks, keep_nebraska=True):
    """Return list of dicts with x0,x1 (px) and z0,z1 (px, up), snapped."""
    items = []
    for name, x0, y0, x1, y1, shape in blocks:
        if name == "nebraska" and not keep_nebraska:
            continue
        items.append(dict(name=name, x0=x0, x1=x1, h=y1 - y0,
                          zb=GROUND_Y - y1, shape=shape))
    items.sort(key=lambda b: (b["zb"], b["name"]))
    placed = []
    for b in items:
        support = 0.0
        for p in placed:
            ov = min(b["x1"], p["x1"]) - max(b["x0"], p["x0"])
            if ov > 0.5 and p["z1"] <= b["zb"] + b["h"] * 0.5:
                support = max(support, p["z1"])
        b["z0"] = support
        b["z1"] = support + b["h"]
        placed.append(b)
    # the tiny post must be exactly as tall as the pad+cushion stack it pairs with
    by = {b["name"]: b for b in placed}
    if "nebraska" in by:
        n = by["nebraska"]
        n["z1"] = by["cushion"]["z1"]
        n["h"] = n["z1"] - n["z0"]
    return placed


# --------------------------------------------------------------------------
# Geometry
# --------------------------------------------------------------------------
def rounded_box(w, h, d, r, seg=12):
    """Box w(x) h(z) d(y) with all edges rounded r, centred at origin."""
    r = min(r, w / 2 - 1e-3, h / 2 - 1e-3, d / 2 - 1e-3)
    if r <= 0.05:
        return m3d.Manifold.cube([w, d, h], center=True)
    pts = []
    s = m3d.Manifold.sphere(r, seg)
    for sx in (-1, 1):
        for sy in (-1, 1):
            for sz in (-1, 1):
                pts.append(s.translate([sx * (w / 2 - r), sy * (d / 2 - r), sz * (h / 2 - r)]))
    return m3d.Manifold.batch_hull(pts)


def soft_profile_box(w, h, d, r, seg=24):
    """Rounded in the front profile (x/z corners) only, flat top/bottom kept
    for stacking: a rounded-rectangle extruded along depth, with the
    top/bottom flats intact (r limited so a contact flat remains)."""
    r = min(r, h * 0.45, w * 0.45)
    cs = m3d.CrossSection.square([w, h], center=True)
    if r > 0.05:
        cs = m3d.CrossSection.square([w - 2 * r, h - 2 * r], center=True).offset(
            r, m3d.JoinType.Round, quality=seg)
        # restore flat contact bands top and bottom
        flat = m3d.CrossSection.square([w - 2 * r, h], center=True)
        cs = cs + flat
    ext = m3d.Manifold.extrude(cs, d).translate([0, 0, -d / 2])
    # extrude is along +z; rotate so profile is x/z and depth along y
    return ext.rotate([90, 0, 0])


def wobble_block(w, h, d, amt, rng):
    """Hand-drawn feel: bottom and top rings jittered independently in x/y,
    so faces lean slightly, while the top and bottom stay flat planes."""
    def ring(z):
        out = []
        for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
            jx, jy = rng.uniform(-amt, amt, 2)
            out.append([sx * w / 2 + jx, sy * d / 2 + jy, z])
        return out
    v = np.array(ring(-h / 2) + ring(h / 2))
    return m3d.Manifold.hull_points(v)


def wobble_round_block(w, h, d, amt, r, rng, seg=40):
    """Wobbly block with rounded corners and edges. Spheres sit at the
    jittered corners; all spheres in a ring share one height, so the hull's
    top and bottom are still flat planes for stacking."""
    r = max(0.3, min(r, w * 0.45, d * 0.45, h * 0.45))
    balls = []
    for z in (-h / 2 + r, h / 2 - r):
        for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
            jx, jy = rng.uniform(-amt, amt, 2)
            balls.append(m3d.Manifold.sphere(r, seg).translate(
                [sx * (w / 2 - r) + jx, sy * (d / 2 - r) + jy, z]))
    return m3d.Manifold.batch_hull(balls)


def concrete_texture(tm, seed, amp=0.15, pit_depth=0.2):
    """Cast-concrete surface: soft lumpy noise plus small air-hole pits.
    Displacement only goes inward and skips the flat top and bottom faces,
    so outer sizes and stacking contacts are unchanged."""
    from scipy.spatial import cKDTree
    rng = np.random.default_rng(seed)
    v = tm.vertices.copy()
    n = tm.vertex_normals
    z0, z1 = v[:, 2].min(), v[:, 2].max()
    flat = ((np.abs(v[:, 2] - z0) < 1e-3) | (np.abs(v[:, 2] - z1) < 1e-3)) & (np.abs(n[:, 2]) > 0.95)
    # lumpy noise: a handful of random plane waves at 2.5-9 mm wavelengths
    lump = np.zeros(len(v))
    for _ in range(10):
        k = rng.normal(size=3); k /= np.linalg.norm(k)
        lam = rng.uniform(2.5, 9.0)
        lump += np.sin(v @ k * 2 * np.pi / lam + rng.uniform(0, 2 * np.pi))
    lump = (lump - lump.min()) / (np.ptp(lump) + 1e-9)
    disp = amp * lump
    # air-hole pits, roughly one per 20 mm^2 of surface
    area = tm.area
    npits = int(area / 20)
    if npits:
        idx = rng.choice(len(v), npits, replace=True)
        centres = v[idx]
        radii = rng.uniform(0.5, 1.2, npits)
        tree = cKDTree(v)
        for c, r in zip(centres, radii):
            js = np.array(tree.query_ball_point(c, r), dtype=int)
            if len(js):
                dd = np.linalg.norm(v[js] - c, axis=1)
                disp[js] += pit_depth * (1 - (dd / r) ** 2)
    disp[flat] = 0
    tm.vertices = v - n * disp[:, None]
    return tm


def to_trimesh(m):
    mesh = m.to_mesh()
    return trimesh.Trimesh(vertices=np.asarray(mesh.vert_properties)[:, :3],
                           faces=np.asarray(mesh.tri_verts), process=True)


def build(style="cubic", edges="round", wobble=0.9, scale=0.5, min_mm=4.0,
          relief_depth=20.0, max_depth=70.0, keep_nebraska=True, seed=7):
    rng = np.random.default_rng(seed)
    stack = solve_stack(BLOCKS, keep_nebraska)
    parts = []
    for b in stack:
        cx = (b["x0"] + b["x1"]) / 2 * scale
        w = max((b["x1"] - b["x0"]) * scale, min_mm)
        h = max(b["h"] * scale, min_mm * 0.75)
        z0 = b["z0"] * scale
        if style == "relief":
            d = relief_depth
        else:  # cubic: footprint roughly as deep as wide
            d = float(np.clip(w * 0.85, min_mm, max_depth))
        parts.append(dict(name=b["name"], cx=cx, w=w, h=h, d=d, z0=z0, shape=b["shape"]))

    # re-stack after min-size clamps changed some heights
    parts.sort(key=lambda p: p["z0"])
    for i, p in enumerate(parts):
        sup = 0.0
        for q in parts[:i]:
            ov = min(p["cx"] + p["w"] / 2, q["cx"] + q["w"] / 2) - max(p["cx"] - p["w"] / 2, q["cx"] - q["w"] / 2)
            if ov > 0.2 and q["z0"] + 0.01 < p["z0"]:
                sup = max(sup, q["z0"] + q["h"])
        p["z0"] = sup
    # level: a block resting on two stacks needs both to reach its underside,
    # so stretch any near-miss supporter (gap < 1.5 mm) up to meet it
    for p in parts:
        for q in parts:
            ov = min(p["cx"] + p["w"] / 2, q["cx"] + q["w"] / 2) - max(p["cx"] - p["w"] / 2, q["cx"] - q["w"] / 2)
            top = q["z0"] + q["h"]
            if ov > 0.2 and p["z0"] - 1.5 < top < p["z0"] - 1e-6:
                q["h"] = p["z0"] - q["z0"]
    nb = {p["name"]: p for p in parts}
    if "nebraska" in nb:
        nb["nebraska"]["h"] = nb["cushion"]["z0"] + nb["cushion"]["h"] - nb["nebraska"]["z0"]

    out = []
    for p in parts:
        w, h, d = p["w"], p["h"], p["d"]
        small = min(w, h, d)
        if wobble > 0 and edges == "round":
            r = small * (0.42 if p["shape"] == "soft" else 0.25)
            m = wobble_round_block(w, h, d, wobble * min(1.0, small / 12), min(r, 6.0), rng)
        elif wobble > 0:
            m = wobble_block(w, h, d, wobble * min(1.0, small / 12), rng)
        elif p["shape"] == "soft" and edges != "sharp":
            m = soft_profile_box(w, h, d, small * 0.35)
        elif edges == "round":
            m = rounded_box(w, h, d, min(1.5, small * 0.2))
        elif edges == "chamfer":
            c = min(1.0, small * 0.15)
            m = m3d.Manifold.hull_points(np.array([
                [sx * (w / 2 - (c if k else 0)), sy * (d / 2 - (0 if k else c)), sz * h / 2]
                for sx in (-1, 1) for sy in (-1, 1) for sz in (-1, 1) for k in (0, 1)]))
        else:
            m = m3d.Manifold.cube([w, d, h], center=True)
        m = m.translate([p["cx"], 0, p["z0"] + h / 2])
        out.append((p, m))
    return out


# three close concrete greys (light, mid, warm); picked per block
CONCRETE = {"light": "#cfccc6", "mid": "#b3b1ac", "warm": "#bdb6aa"}


def export(parts, outdir, combined=True, texture=False, seed=7):
    os.makedirs(outdir, exist_ok=True)
    meta = []
    scene = []
    crng = np.random.default_rng(seed + 1)
    names = list(CONCRETE)
    for i, (p, m) in enumerate(parts):
        if texture:  # even ~1 mm triangles so the texture has vertices to move
            m = m.refine_to_length(1.1)
        tm = to_trimesh(m)
        if texture:
            tm = concrete_texture(tm, seed * 1000 + i)
        scene.append(tm)
        # printable orientation: own bottom on the bed, centred
        pm = tm.copy()
        pm.apply_translation([-p["cx"], 0, -p["z0"]])
        pm.export(os.path.join(outdir, f"{i:02d}_{p['name']}.stl"))
        meta.append(dict(i=i, name=p["name"], w=round(p["w"], 2), d=round(p["d"], 2),
                         h=round(p["h"], 2), x=round(p["cx"], 2), z=round(p["z0"], 2),
                         colour=names[crng.integers(len(names))]))
    if combined:
        trimesh.util.concatenate(scene).export(os.path.join(outdir, "assembly.stl"))
    with open(os.path.join(outdir, "parts.json"), "w") as f:
        json.dump(meta, f, indent=1)
    return meta


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--style", default="cubic", choices=["relief", "cubic"])
    ap.add_argument("--edges", default="round", choices=["sharp", "round", "chamfer"])
    ap.add_argument("--wobble", type=float, default=0.9)
    ap.add_argument("--scale", type=float, default=0.5, help="mm per drawing pixel")
    ap.add_argument("--no-nebraska", action="store_true")
    ap.add_argument("--relief", action="store_true",
                    help="also cut a light concrete relief into the printed sides (off by default; "
                         "the concrete look normally comes from the texture map and fuzzy skin)")
    ap.add_argument("--glb", default="", help="also write a concrete-textured GLB view here")
    ap.add_argument("--out", default="stl")
    a = ap.parse_args()
    parts = build(a.style, a.edges, a.wobble, a.scale, keep_nebraska=not a.no_nebraska)
    meta = export(parts, a.out, texture=a.relief)
    if a.glb:
        from concrete_map import export_glb
        export_glb(parts, meta, a.glb)
    print(f"{len(meta)} parts -> {a.out}")
