"""Our own base with the real Droid-post thread on top, so the cradle screws onto it
exactly as it screws onto the Droid body.  Run: python base.py -> vr_stand_base.stl
Print: flat on the plate, no supports (the thread is vertical)."""
from pathlib import Path
import tempfile

import cadquery as cq
import manifold3d as mf
import numpy as np
import trimesh

import thread as th
import vr_stand as vs

HERE = Path(__file__).parent
top_chamfer = 1.2        # mm lead-in on the thread's top end


def build():
    with tempfile.TemporaryDirectory() as d:
        f = Path(d) / "b.stl"
        cq.exporters.export(vs.build_base(stub=False), str(f), tolerance=0.01, angularTolerance=0.1)
        b = trimesh.load(f)
    body = mf.Manifold(mf.Mesh(np.asarray(b.vertices, np.float32), np.asarray(b.faces, np.uint32)))
    z1 = th.shoulder_z + th.length
    trim = (mf.Manifold.cylinder(th.length - top_chamfer + 0.5, th.r_major + 1, circular_segments=128)
            .translate((0, 0, th.shoulder_z - 0.5))
            + mf.Manifold.cylinder(top_chamfer, th.r_major, th.r_minor - 0.4, circular_segments=128)
            .translate((0, 0, z1 - top_chamfer)))
    male = th.male(th.shoulder_z - 0.5, z1) ^ trim
    cable = mf.Manifold.cylinder(400, vs.cable_d / 2, circular_segments=96).translate((0, 0, vs.base_t + 6))
    g = ((body + male) - cable).to_mesh()
    return trimesh.Trimesh(g.vert_properties[:, :3], g.tri_verts)


if __name__ == "__main__":
    m = build()
    m.export(HERE / "vr_stand_base.stl")
    e = m.extents
    print(f"vr_stand_base: {e[0]:.1f} x {e[1]:.1f} x {e[2]:.1f} mm, watertight={m.is_watertight}, volume={m.volume/1000:.0f} cm3")
