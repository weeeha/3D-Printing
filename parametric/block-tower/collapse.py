"""Collapsed tower: pull the tiny post out and let physics knock it down.

Every block is convex, so MuJoCo's convex-hull collision is exact. The
resting poses are written as a layout (collapse.json) and as one fused,
printable sculpture (blocks overlapped a hair so they print as one piece).

    python collapse.py --seed 1 --push 0.0 --out build/collapse_s1
"""
import argparse
import json
import os

import numpy as np
import mujoco
import trimesh
import manifold3d as m3d

from block_tower import build, to_trimesh

DENSITY = 1.24e-6  # PLA, kg per mm^3
MM = 0.001          # simulate in metres


def simulate(seed=1, push=0.0, keep_post=False, seconds=8.0, record=None, radius=110.0,
             tip=0.0, tip_dir=0.0, slip=1.0):
    """Drop the tower with the post gone. push = random sideways speed (m/s)
    given to the upper blocks, for variety. Returns [(name, trimesh at rest)]."""
    parts = build()
    rng = np.random.default_rng(seed)
    assets, bodies, keep = [], [], []
    for p, m in parts:
        if p["name"] == "nebraska" and not keep_post:
            continue
        tm = to_trimesh(m)
        com = tm.center_mass
        v = (tm.vertices - com) * MM
        n = p["name"]
        assets.append(f'<mesh name="{n}" vertex="{" ".join(f"{x:.6f}" for x in v.ravel())}"/>')
        mu = rng.uniform(0.7, 0.85)
        bodies.append(
            f'<body name="{n}" pos="{com[0]*MM:.6f} {com[1]*MM:.6f} {com[2]*MM:.6f}"><freejoint/>'
            f'<geom type="mesh" mesh="{n}" density="1240" friction="{mu:.3f} 0.002 0.0001"/></body>')
        keep.append((n, tm, com))
    xml = f"""<mujoco><option timestep="0.0005" gravity="0 0 -9.81" cone="elliptic" impratio="5"/>
<default><geom solref="0.008 1" solimp="0.95 0.99 0.0005" condim="4"/></default>
<asset>{''.join(assets)}</asset>
<worldbody><geom type="plane" size="2 2 0.1" friction="0.8 0.005 0.0005"/>{''.join(bodies)}</worldbody></mujoco>"""
    model = mujoco.MjModel.from_xml_string(xml)
    data = mujoco.MjData(model)
    if push:
        for i, (n, tm, com) in enumerate(keep):
            if com[2] > 120:
                data.qvel[6 * i:6 * i + 2] = rng.normal(0, push, 2)
    if tip:
        # start everything above the slab rotating over, as if the tower lost its
        # footing: spin rate `tip` rad/s, falling toward tip_dir degrees
        # (0 = toward the missing post, 90 = toward the viewer)
        a = np.radians(tip_dir)
        fall = np.array([np.cos(a), -np.sin(a), 0.0])
        axis = np.cross([0, 0, 1.0], fall)          # right-hand rule tips top toward `fall`
        omega = axis * tip
        pivot = np.array([167.75 * np.cos(a), -35 * np.sin(a), 25.0]) * MM
        for i, (n, tm, com) in enumerate(keep):
            if com[2] > 30:
                r = com * MM - pivot
                w = omega * rng.uniform(0.85, 1.15)
                data.qvel[6 * i:6 * i + 3] += np.cross(w, r)
                data.qvel[6 * i + 3:6 * i + 6] = w
    steps = int(seconds / model.opt.timestep)
    mu0 = model.geom_friction[:, 0].copy()
    model.geom_friction[:, 0] = mu0 * slip      # slippery while falling ...
    for k in range(steps):
        if k == int(1.5 / model.opt.timestep):
            model.geom_friction[:, 0] = mu0     # ... then grippy so the heap settles
        mujoco.mj_step(model, data)
        if record is not None and k % int(1 / 30 / model.opt.timestep) == 0:
            record.append((data.xpos[1:].copy(), data.xquat[1:].copy()))
    # gather: blocks that skidded off past `radius` (mm) from the heap are
    # dropped back onto it from above and the pile re-settles, so the heap
    # fits the print bed as one piece
    mass = model.body_mass[1:]
    for _ in range(4):
        xy = data.xpos[1:, :2] / MM
        big = mass > np.percentile(mass, 70)
        centre = (xy[big] * mass[big, None]).sum(0) / mass[big].sum()
        far = np.linalg.norm(xy - centre, axis=1) > radius
        if not far.any():
            break
        for i in np.where(far)[0]:
            ang = rng.uniform(0, 2 * np.pi)
            rr = rng.uniform(0.0, 0.6) * radius
            q = 7 * i
            data.qpos[q:q + 3] = [(centre[0] + rr * np.cos(ang)) * MM,
                                  (centre[1] + rr * np.sin(ang)) * MM,
                                  rng.uniform(0.16, 0.22)]
            qu = rng.normal(size=4)
            data.qpos[q + 3:q + 7] = qu / np.linalg.norm(qu)
        data.qvel[:] = 0
        for k in range(int(3.0 / model.opt.timestep)):
            mujoco.mj_step(model, data)
    out = []
    for i, (n, tm, com) in enumerate(keep):
        R = data.xmat[i + 1].reshape(3, 3)
        v = (tm.vertices - com) @ R.T + data.xpos[i + 1] / MM
        out.append((n, trimesh.Trimesh(v, tm.faces, process=False)))
    return out


def export(rest, outdir, post_pos=None):
    os.makedirs(outdir, exist_ok=True)
    meta = []
    for i, (name, tm) in enumerate(rest):
        tm.export(os.path.join(outdir, f"{i:02d}_{name}.stl"))
        meta.append(dict(i=i, name=name, x=0, z=0, w=0, d=0, h=0))
    with open(os.path.join(outdir, "parts.json"), "w") as f:
        json.dump(meta, f, indent=1)
    return meta


PRESETS = {  # the four previewed collapses; Nick first chose "heap", then "spread" (final)
    "toppled": dict(seed=1, push=0.3, tip=3.0, tip_dir=0, slip=0.3),
    "heap": dict(seed=3, push=0.3, tip=3.0, tip_dir=70, slip=0.3),
    "rubble": dict(seed=8, push=0.3, tip=3.0, tip_dir=45, slip=0.25),
    "spread": dict(seed=7, push=0.3, tip=3.0, tip_dir=-10, slip=0.25),
}


def fit_to_bed(tm, bed=(228.0, 256.0)):
    """Turn the heap about z to the angle with the smallest footprint, then
    shrink it evenly only if it still overhangs the bed (the default bed is a
    256 mm plate with the filament-cutter zone taking one side down to ~228)."""
    xy = tm.vertices[:, :2]
    best = None
    for d in np.arange(0, 180, 0.5):
        a = np.radians(d)
        R = np.array([[np.cos(a), -np.sin(a)], [np.sin(a), np.cos(a)]])
        e = np.ptp(xy @ R.T, axis=0)
        k = max(e[0] / bed[0], e[1] / bed[1])
        if best is None or k < best[0]:
            best = (k, d)
    k, d = best
    tm = tm.copy()
    tm.apply_transform(trimesh.transformations.rotation_matrix(np.radians(d), [0, 0, 1]))
    s = min(1.0, 1.0 / k)
    if s < 1.0:
        tm.apply_scale(s)
    lo, hi = tm.bounds
    tm.apply_translation([-(lo[0] + hi[0]) / 2, -(lo[1] + hi[1]) / 2, -lo[2]])
    return tm, d, s


def fuse(rest, plate=0.0, settle=0.5):
    """One printable sculpture: each block is swept `settle` mm downward so
    resting contacts overlap, everything is unioned and the bottom is cut flat
    at z=0. No ground plate by default (Nick wants only the blocks printed), so
    bits lying apart print as separate islands; plate=1.2 adds one."""
    solids = []
    for _, tm in rest:
        v = tm.vertices
        pts = np.vstack([v, v - [0, 0, settle]])
        solids.append(m3d.Manifold.hull_points(pts))
    heap = m3d.Manifold.batch_boolean(solids, m3d.OpType.Add)
    big = 2000
    heap = heap ^ m3d.Manifold.cube([big, big, big]).translate([-big / 2, -big / 2, 0])
    # ground plate: convex footprint of everything touching the ground, +3 mm
    if plate > 0:
        foot = heap.slice(0.05).hull().offset(3.0, m3d.JoinType.Round)
        heap = heap + m3d.Manifold.extrude(foot, plate)
    tm = to_trimesh(heap)
    parts = tm.split(only_watertight=False)
    return tm, len(parts)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--preset", choices=list(PRESETS), default="spread")
    ap.add_argument("--no-fit", action="store_true", help="keep full size and original angle")
    ap.add_argument("--seed", type=int, default=None)
    ap.add_argument("--push", type=float, default=0.0)
    ap.add_argument("--slip", type=float, default=1.0, help="friction scale for the first 1.5 s")
    ap.add_argument("--tip", type=float, default=0.0, help="spin rate rad/s tipping the tower over")
    ap.add_argument("--tip-dir", type=float, default=0.0, help="degrees: 0 toward the post, 90 toward viewer")
    ap.add_argument("--out", default="collapsed")
    a = ap.parse_args()
    cfg = dict(PRESETS[a.preset])
    if a.seed is not None:
        cfg.update(seed=a.seed, push=a.push, tip=a.tip, tip_dir=a.tip_dir, slip=a.slip)
    rest = simulate(**cfg)
    export(rest, a.out)
    heap, pieces = fuse(rest)
    heap.export(os.path.join(a.out, "collapsed_heap_fullsize.stl"))
    note = ""
    if not a.no_fit:
        heap, ang, sc = fit_to_bed(heap)
        heap.export(os.path.join(a.out, "collapsed_heap.stl"))
        note = f" (turned {ang:.1f} deg, scaled {sc*100:.0f}% to fit the bed)"
    lo, hi = heap.bounds
    print(f"{len(rest)} blocks at rest -> {a.out}; fused heap {pieces} piece(s), "
          f"{hi[0]-lo[0]:.1f} x {hi[1]-lo[1]:.1f} x {hi[2]-lo[2]:.1f} mm{note}, watertight={heap.is_watertight}")
