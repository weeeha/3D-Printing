"""Plant critters: little printed animals that live on house-plant branches.

  monkeys   hang under a branch by their hands or tail (open hook, no flex)
  birds     sit on top of a branch on a snap-on clip, or hang under it
  chickens  a hen and four chicks with flat bottoms, for a shelf or a pot rim

Everything is built from smooth-blended spheres, ellipsoids and tapered tubes
(sdf.py) and meshed with marching cubes, so the figures come out soft and
chunky, with no thin parts under about 1.2 mm.

Branch fit
  Hooks (monkeys, flying bird) are open hooks that just drape over the branch:
  the S size fits branches up to 8 mm thick, the L size up to 14 mm.
  Clips (perched birds) snap on and grip: the number in the file name is the
  branch diameter it is made for, and it holds branches about 1.5 mm thinner
  to 0.5 mm thicker than that.

Printing (Bambu P1S, PLA or PETG, 0.2 mm layers, 15% infill, 3 walls)
  Monkeys and birds print standing up, as exported, with tree supports
  (auto, "tree (organic)"). Chickens print as exported with no supports.
  Hooks and clips are printed in the same piece, so print hook pieces at
  100% scale or the branch fit changes.

Run: python3 critters.py            (all pieces, STL + preview PNGs)
     python3 critters.py monkey_hang (only names containing that text)
Outputs go to ../../print/plant-critters/ (STL) and this folder (PNG).
"""
import os
import sys

import numpy as np
import trimesh

import render
from sdf import arc, capsule, chain, ellipsoid, mesh, rot, sphere, union

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, '..', '..', 'print', 'plant-critters')

# ============================================================
# PARAMETERS (mm)
# ============================================================
HOOK_SIZES = {'S': 8.0, 'L': 14.0}   # largest branch each hook size fits
HOOK_CLEAR = 0.8                     # extra room inside a hook
CLIP_SIZES = [6.0, 9.0, 12.0]        # branch diameters for the snap clips
CLIP_T = 2.4                         # clip band thickness
CLIP_W = 8.0                         # clip band width along the branch
CLIP_GAP_DEG = 110                   # clip opening at the bottom
STEP = 0.3                           # mesh resolution
FACES = 120_000                      # faces kept per STL after decimation

COL = dict(monkey=(150, 98, 60), face=(214, 170, 128), bird=(88, 140, 196),
           bird2=(196, 112, 70), hen=(236, 226, 208), chick=(246, 206, 80),
           branch=(110, 84, 56), leaf=(86, 140, 70))


# ============================================================
# MONKEYS
# ============================================================
def monkey_head(c, r=8.0, up=1, turn=0.0):
    """Skull, muzzle, ears, eyes and a smile. up=-1 for an upside-down monkey."""
    c = np.asarray(c, float)
    t = np.radians(turn)

    def at(dx, dy, dz):  # offset in head frame, turned around Z
        x = dx * np.cos(t) - dy * np.sin(t)
        y = dx * np.sin(t) + dy * np.cos(t)
        return c + np.array([x, y, dz * up]) * r

    R = rot(rz=turn)
    head = union([
        sphere(c, r),
        ellipsoid(at(0, -0.62, -0.28), np.array([0.6, 0.45, 0.46]) * r, R),   # muzzle
        ellipsoid(at(0, -0.5, 0.2), np.array([0.72, 0.4, 0.42]) * r, R),      # brow plate
        ellipsoid(at(1.0, 0.05, 0.12), np.array([0.2, 0.3, 0.34]) * r, R),    # ears
        ellipsoid(at(-1.0, 0.05, 0.12), np.array([0.2, 0.3, 0.34]) * r, R),
    ], k=0.25 * r)
    for s in (1, -1):
        head = head.cut(sphere(at(1.16 * s, -0.16, 0.12), 0.19 * r), 0.3)      # ear hollow
        head = head.cut(sphere(at(0.33 * s, -0.86, 0.16), 0.2 * r), 0.4)       # eye socket
        head = head.blend(sphere(at(0.33 * s, -0.8, 0.16), 0.13 * r), 0.2)     # eye
        head = head.cut(sphere(at(0.13 * s, -1.06, -0.18), 0.06 * r), 0.15)    # nostril
    m = at(0, -1.0, -0.12)
    a0, a1 = (215, 325) if up > 0 else (35, 145)
    smile = arc((m[0], m[1] - 0.04 * r, m[2]), 'y', 0.3 * r, 0.055 * r, a0, a1)
    return head.cut(smile, 0.3)


def monkey_body(torso_c, torso_R=None, belly=True):
    parts = [ellipsoid(torso_c, (8.2, 7.0, 11.0), torso_R)]
    if belly:
        bc = np.asarray(torso_c) + (torso_R if torso_R is not None else np.eye(3)) @ np.array([0, -3.6, -1.0])
        parts.append(ellipsoid(bc, (6.0, 4.2, 8.0), torso_R))
    return union(parts, 2.0)


def leg(hip, knee, foot, toe_dir=(0, -1, 0)):
    toe_dir = np.asarray(toe_dir, float); toe_dir /= np.linalg.norm(toe_dir)
    f = np.asarray(foot, float)
    return union([chain([hip, knee, foot], [3.3, 2.7, 2.3], 1.0),
                  capsule(f, f + 3.8 * toe_dir, 2.4, 2.0)], 1.2)


def arm(shoulder, elbow, wrist, r=(2.8, 2.4, 2.3)):
    return chain([shoulder, elbow, wrist], list(r), 1.0)


def hand_hook(x, Rh, r_tip=2.1, r_base=2.4):
    """Hand curled over the branch: from front (-Y) over the top to behind it."""
    return arc((x, 0, 0), 'x', Rh, r_tip, -45, 180, r_end=r_base)


def monkey_hang(branch_d):
    """Hangs by both hands, legs tucked, tail curling."""
    Rh = branch_d / 2 + HOOK_CLEAR + 2.4
    zs = -Rh  # body hangs from here
    hx = 6.5
    parts = [hand_hook(hx, Rh), hand_hook(-hx, Rh)]
    for s in (1, -1):
        parts.append(arm((8.6 * s, -1.0, zs - 15), (9.4 * s, -3.5, zs - 6), (hx * s, -Rh, 0.0)))
    head = monkey_head((0, -4.5, zs - 9.5), 8.0)
    tc = (0, -0.5, zs - 24)
    body = monkey_body(tc, rot(rx=-6))
    legs = [leg((4.6 * s, -1.5, zs - 31), (7.8 * s, -8.5, zs - 35), (6.0 * s, -6.5, zs - 43),
                (0.15 * s, -0.6, -0.8)) for s in (1, -1)]
    tail = chain([(0, 5.5, zs - 30), (0, 10, zs - 34), (0, 11.5, zs - 42), (0, 8.5, zs - 47),
                  (0, 5.5, zs - 45), (0, 6.5, zs - 42)], [2.3, 2.1, 1.9, 1.8, 1.7, 1.6], 0.8)
    return union([union(parts, 1.5), head, body] + legs + [tail], 1.8)


def monkey_banana(branch_d):
    """Hangs by one hand and waves a banana with the other."""
    Rh = branch_d / 2 + HOOK_CLEAR + 2.4
    zs = -Rh
    hx = 0.5
    parts = [hand_hook(hx, Rh, 2.2, 2.6),
             arm((7.5, -1.5, zs - 15), (6.5, -4.5, zs - 6), (hx, -Rh, 0.0), (2.9, 2.6, 2.5))]
    head = monkey_head((-3.0, -5.0, zs - 11.5), 8.0, turn=-12)
    tc = (-0.5, -0.5, zs - 25)
    body = monkey_body(tc, rot(ry=8))
    free = arm((-8.0, -2.0, zs - 18), (-15.0, -6.0, zs - 24), (-17.5, -10.0, zs - 16))
    banana = union([arc((-23.0, -11.0, zs - 15), 'y', 6.5, 1.3, -25, 55, r_end=2.0),
                    capsule((-17.0, -11.0, zs - 18.5), (-17.5, -10.0, zs - 15.8), 1.0)], 0.6)
    legs = [leg((4.5, -1.5, zs - 32), (5.0, -6.0, zs - 41), (4.0, -4.0, zs - 49), (0.2, -0.7, -0.6)),
            leg((-5.5, -1.5, zs - 32), (-10.5, -8.0, zs - 34), (-9.5, -7.5, zs - 42), (-0.2, -0.7, -0.6))]
    tail = chain([(1.0, 5.5, zs - 31), (4.0, 10.5, zs - 36), (7.0, 11.0, zs - 43), (9.5, 7.5, zs - 46),
                  (10.0, 5.0, zs - 42)], [2.3, 2.1, 1.9, 1.8, 1.7], 0.8)
    return union([union(parts, 1.5), head, body, free] + legs + [tail], 1.8), banana


def monkey_tail(branch_d):
    """Hangs upside down by its tail, arms dangling."""
    Rh = branch_d / 2 + HOOK_CLEAR + 2.2
    zs = -Rh
    hook = arc((0, 0, 0), 'x', Rh, 1.9, -45, 180, r_end=2.2)
    tail = chain([(0, -Rh, 0.0), (0, -Rh + 0.5, zs - 1.5), (0, 1.5, zs - 7)], [2.2, 2.3, 2.5], 1.0)
    tc = (0, -1.0, zs - 19)
    body = monkey_body(tc, rot(rx=180 + 8))
    head = monkey_head((0, -4.0, zs - 36.5), 8.0, up=-1)
    arms = [arm((8.0 * s, -2.0, zs - 26), (10.5 * s, -5.0, zs - 36), (9.5 * s, -8.0, zs - 45))
            for s in (1, -1)]
    hands = [ellipsoid((9.5 * s, -8.5, zs - 46.5), (2.6, 2.6, 3.0)) for s in (1, -1)]
    legs = [leg((4.6 * s, -1.0, zs - 11), (8.5 * s, -7.5, zs - 9), (7.5 * s, -6.0, zs - 1.5),
                (0.1 * s, -0.5, 0.85)) for s in (1, -1)]
    return union([hook, tail, body, head] + arms + hands + legs, 1.8)


# ============================================================
# BIRDS
# ============================================================
def clip(branch_d):
    """Snap clip around a branch along X, opening at the bottom."""
    Rc = branch_d / 2 + CLIP_T / 2
    half = CLIP_GAP_DEG / 2
    band = arc((0, 0, 0), 'x', Rc, CLIP_T / 2, -90 + half, 270 - half, width=CLIP_W, round_=0.9)
    # rounded lead-in lips at both tips, flaring outward
    tips = []
    for a in (np.radians(-90 + half), np.radians(270 - half)):
        p = np.array([0, Rc * np.cos(a), Rc * np.sin(a)])
        out = np.array([0, np.cos(a), np.sin(a)]) * 1.2 + np.array([0, 0, -0.9])
        tips.append(capsule(p + [-CLIP_W / 2 + 1.4, 0, 0], p + [CLIP_W / 2 - 1.4, 0, 0], 1.3)
                    .blend(capsule(p + out + [-CLIP_W / 2 + 1.5, 0, 0], p + out + [CLIP_W / 2 - 1.5, 0, 0], 1.1), 0.8))
    return union([band] + tips, 0.6), Rc + CLIP_T / 2


def bird_head(c, r, beak_dir=(0, -1, 0), beak_len=4.5, beak_r=1.6):
    c = np.asarray(c, float)
    d = np.asarray(beak_dir, float); d /= np.linalg.norm(d)
    head = sphere(c, r)
    b0 = c + d * (r - 0.6)
    head = head.blend(capsule(b0, b0 + d * beak_len, beak_r, 0.35), 0.6)
    side = np.cross(d, [0, 0, 1.0]); side /= np.linalg.norm(side)
    for s in (1, -1):
        e = c + d * 0.55 * r + side * s * 0.68 * r + np.array([0, 0, 0.25 * r])
        head = head.cut(sphere(e, 0.22 * r), 0.35).blend(sphere(e - d * 0.05 * r, 0.15 * r), 0.15)
    return head


def bird_robin(branch_d):
    cl, zt = clip(branch_d)
    feet = [ellipsoid((2.6 * s, -1.0, zt + 0.4), (1.6, 3.2, 1.2)) for s in (1, -1)]
    body = ellipsoid((0, 1.5, zt + 9.0), (8.0, 11.0, 8.3), rot(rx=-14))
    chest = ellipsoid((0, -3.5, zt + 9.0), (7.0, 6.0, 7.2))
    head = bird_head((0, -6.5, zt + 17.5), 6.2, (0, -1, -0.12))
    wings = [ellipsoid((6.4 * s, 3.5, zt + 10.5), (2.2, 9.0, 5.3), rot(rx=-18, rz=-7 * s)) for s in (1, -1)]
    tail = ellipsoid((0, 13.0, zt + 6.0), (4.6, 7.0, 1.5), rot(rx=22))
    return union([cl] + feet + [body, chest, head] + wings + [tail], 1.6)


def bird_wren(branch_d):
    cl, zt = clip(branch_d)
    feet = [ellipsoid((2.6 * s, -1.0, zt + 0.4), (1.6, 3.2, 1.2)) for s in (1, -1)]
    body = ellipsoid((0, 0.5, zt + 8.6), (8.4, 9.6, 8.4))
    head = bird_head((1.2, -6.0, zt + 15.5), 5.6, (0.35, -1, 0.05), beak_len=5.5, beak_r=1.3)
    wings = [ellipsoid((6.8 * s, 2.0, zt + 9.5), (2.2, 7.5, 5.0), rot(rx=-12, rz=-6 * s)) for s in (1, -1)]
    tail = ellipsoid((0, 8.2, zt + 12.6), (3.6, 7.8, 1.6), rot(rx=-58))
    return union([cl] + feet + [body, head] + wings + [tail], 1.6)


def bird_flying(branch_d):
    """Wings spread, hangs under the branch from a hook on its back."""
    Rh = branch_d / 2 + HOOK_CLEAR + 2.0
    zb = -Rh - 12.0
    hook = arc((0, 0, 0), 'x', Rh, 1.9, -45, 180, r_end=2.1)
    stem = capsule((0, -Rh, 0), (0, -2.5, zb + 5.0), 2.1, 2.4)
    body = ellipsoid((0, 0, zb), (6.8, 12.0, 6.3), rot(rx=6))
    head = bird_head((0, -11.5, zb + 2.5), 5.4, (0, -1, -0.1))
    wings = [ellipsoid((12.5 * s, 0.5, zb + 2.8), (11.5, 6.5, 1.7), rot(ry=-14 * s, rz=8 * s)) for s in (1, -1)]
    tips = [ellipsoid((21.0 * s, 3.0, zb + 5.0), (5.0, 4.0, 1.4), rot(ry=-22 * s, rz=20 * s)) for s in (1, -1)]
    tail = ellipsoid((0, 13.0, zb + 0.5), (5.5, 6.5, 1.4), rot(rx=-6))
    return union([hook, stem, body, head] + wings + tips + [tail], 1.6)


# ============================================================
# CHICKENS (flat bottoms, no supports)
# ============================================================
def hen():
    body = ellipsoid((0, 1.0, 8.5), (11.0, 13.5, 11.0), rot(rx=-8))
    breast = ellipsoid((0, -7.5, 12.0), (8.0, 6.0, 8.5))
    neck = capsule((0, -6.5, 16.0), (0, -9.5, 22.0), 5.2, 4.6)
    head = bird_head((0, -10.5, 24.0), 5.8, (0, -1, -0.15), beak_len=3.4, beak_r=1.6)
    comb = union([sphere((0, -13.0, 29.0), 1.6), sphere((0, -11.2, 30.0), 2.0),
                  sphere((0, -9.0, 29.6), 1.8), sphere((0, -7.4, 28.4), 1.4)], 0.6)
    wattle = ellipsoid((0, -14.6, 20.6), (1.3, 1.5, 2.3))
    wings = [ellipsoid((9.6 * s, 2.5, 11.0), (2.8, 10.0, 6.5), rot(rx=-12)) for s in (1, -1)]
    tail = union([ellipsoid((0, 13.5, 18.5), (2.6, 4.5, 7.5), rot(rx=32)),
                  ellipsoid((3.2, 12.8, 17.5), (2.2, 4.0, 6.5), rot(rx=32, rz=14)),
                  ellipsoid((-3.2, 12.8, 17.5), (2.2, 4.0, 6.5), rot(rx=32, rz=-14))], 1.2)
    return union([body, breast, neck, head, comb, wattle] + wings + [tail], 2.0).floor(0)


def chick(pose):
    body = ellipsoid((0, 1.0, 6.2), (6.0, 7.0, 6.6), rot(rx=-6))
    wings = [ellipsoid((5.4 * s, 1.8, 6.8), (1.6, 4.4, 3.2), rot(rx=-15)) for s in (1, -1)]
    tail = ellipsoid((0, 7.6, 8.2), (2.2, 2.2, 1.4), rot(rx=-30))
    if pose == 'stand':
        head = bird_head((0, -3.4, 13.4), 4.4, (0, -1, -0.1), 2.4, 1.2)
    elif pose == 'peck':
        body = ellipsoid((0, 2.0, 6.0), (6.0, 7.0, 6.4), rot(rx=18))
        tail = ellipsoid((0, 8.4, 10.5), (2.2, 2.2, 1.4), rot(rx=-45))
        head = bird_head((0, -6.8, 4.6), 4.2, (0, -0.55, -0.85), 2.4, 1.2)
    elif pose == 'lookup':
        head = bird_head((0, -2.4, 13.8), 4.4, (0, -0.55, 0.85), 2.6, 1.2)
    elif pose == 'turn':
        head = bird_head((-1.2, -2.8, 13.0), 4.4, (-1, -0.45, 0), 2.4, 1.2)
    else:
        raise ValueError(pose)
    return union([body, head] + wings + [tail], 1.4).floor(0)


# ============================================================
# BUILD
# ============================================================
def to_mesh(shape):
    v, f = mesh(shape, STEP)
    m = trimesh.Trimesh(v, f, process=True)
    if len(m.faces) > FACES:
        import fast_simplification
        v2, f2 = fast_simplification.simplify(m.vertices, m.faces, 1 - FACES / len(m.faces))
        m2 = trimesh.Trimesh(v2, f2, process=True)
        if m2.is_watertight:
            m = m2
    trimesh.repair.fix_normals(m)
    return m


def pieces():
    out = []
    for size, d in HOOK_SIZES.items():
        out.append((f'monkey_hang_{size}', lambda d=d: [(monkey_hang(d), COL['monkey'])], d))
        out.append((f'monkey_banana_{size}', lambda d=d: list(zip(monkey_banana(d), (COL['monkey'], (240, 206, 60)))), d))
        out.append((f'monkey_tail_{size}', lambda d=d: [(monkey_tail(d), COL['monkey'])], d))
        out.append((f'bird_flying_{size}', lambda d=d: [(bird_flying(d), COL['bird'])], d))
    for d in CLIP_SIZES:
        out.append((f'bird_robin_clip{d:g}', lambda d=d: [(bird_robin(d), COL['bird2'])], d))
        out.append((f'bird_wren_clip{d:g}', lambda d=d: [(bird_wren(d), (150, 116, 80))], d))
    out.append(('hen', lambda: [(hen(), COL['hen'])], None))
    for p in ('stand', 'peck', 'lookup', 'turn'):
        out.append((f'chick_{p}', lambda p=p: [(chick(p), COL['chick'])], None))
    return out


def branch_mesh(d, x0=-40, x1=40):
    m = trimesh.creation.cylinder(radius=d / 2, segment=[(x0, 0, 0), (x1, 0, 0)], sections=96)
    v, f = trimesh.remesh.subdivide_to_size(m.vertices, m.faces, 0.4)
    return trimesh.Trimesh(v, f)


def main(filter_=''):
    os.makedirs(OUT, exist_ok=True)
    built = {}
    for name, fn, d in pieces():
        if filter_ and filter_ not in name:
            continue
        shapes = fn()
        meshes = [(to_mesh(s), c) for s, c in shapes]
        if len(meshes) > 1:  # banana is printed as part of the monkey, but coloured in previews
            m = to_mesh(union([s for s, _ in shapes], 0.8))
        else:
            m = meshes[0][0]
        m.export(os.path.join(OUT, name + '.stl'))
        ext = m.extents
        cg = m.center_mass
        print(f'{name:22s} {ext[0]:5.1f} x {ext[1]:5.1f} x {ext[2]:5.1f} mm  '
              f'{m.volume / 1000 * 1.24:4.1f} g PLA (solid)  watertight={m.is_watertight}  '
              f'CG x={cg[0]:+.1f} y={cg[1]:+.1f}')
        built[name] = (meshes, d)
        items = list(meshes)
        if d is not None:
            items.append((branch_mesh(d, m.bounds[0][0] - 10, m.bounds[1][0] + 10), COL['branch']))
        ims = [render.render(items, render.view(az, 12), px=0.12) for az in (-35, 0, 75)]
        H = max(i.height for i in ims)
        from PIL import Image
        sheet = Image.new('RGB', (sum(i.width for i in ims), H), (246, 243, 236))
        x = 0
        for i in ims:
            sheet.paste(i, (x, H - i.height)); x += i.width
        sheet.save(os.path.join(HERE, 'preview', name + '.png'))
    return built


if __name__ == '__main__':
    os.makedirs(os.path.join(HERE, 'preview'), exist_ok=True)
    main(sys.argv[1] if len(sys.argv) > 1 else '')
