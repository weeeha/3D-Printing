"""VR stand for a Meta Quest 3: a bigger head that fills the facial interface, plus our own base.

Phase 1 DRAFT (base shapes only). Face and headset sizes are estimates until Nick measures
his Quest 3; the thread is drawn as a plain bore/stub for now.

Mount: the head screws onto the same post-top thread as the Droid stand by 90Down
(MakerWorld 2121009), measured from Nick's downloaded 3MF on 2026-12-08:
  post Ø55, male thread major Ø42.5 / minor Ø40.0, pitch 3.33, 21.5 long,
  shoulder (top of the Ø55 post) 208 mm above the desk, Ø27 cable hole through.
Our base copies only that interface, so one head fits both bases.

Axes: X = left/right, Y = front/back (headset front at -Y), Z = up. Desk at Z = 0.
Print orientation: head upside down on its top (draft; revisit in phase 2), base flat.
Run:  python vr_stand.py   -> vr_stand_head.stl, vr_stand_base.stl
"""
from pathlib import Path

import cadquery as cq

HERE = Path(__file__).parent

# ============================================================
# PARAMETERS
# ============================================================
# Droid post interface (measured, see docstring)
post_d = 55.0            # mm
thread_major_d = 42.5    # mm
thread_len = 21.5        # mm
shoulder_z = 208.0       # mm above desk
cable_d = 27.0           # mm
thread_clear = 0.6       # mm on diameter (draft bore)

# Head (estimates until Nick measures)
head_w = 156.0           # mm left-right (Droid head is 140)
head_d = 178.0           # mm front-back (Droid head is 168)
head_h = 125.0           # mm
head_z0 = 18.0           # mm head body starts this far above the shoulder
head_side_r = 42.0       # mm vertical-edge rounding
head_top_r = 30.0        # mm top-edge rounding
hub_d = 64.0             # mm boss around the thread
hub_h = 30.0             # mm

# Face plug: fills the foam opening of the facial interface (ESTIMATE)
face_w = 148.0           # mm opening width
face_h = 72.0            # mm opening height
face_r = 26.0            # mm corner radius
face_depth = 20.0        # mm how far the plug reaches into the foam
face_z = 70.0            # mm plug centre above the head body bottom
nose_w = 40.0            # mm nose gap width at the bottom edge
nose_h = 34.0            # mm nose gap height
nose_top_r = 11.0        # mm arch radius at the top of the nose gap
nose_drop = 12.0         # mm tongue reaches this far below the eye area (foam bottom band)

# Our base
base_w = 230.0           # mm
base_d = 190.0           # mm
base_t = 22.0            # mm
base_r = 40.0            # mm corner radius
neck_d0 = 110.0          # mm neck diameter at the plate
neck_h = 70.0            # mm neck height (tapers to post_d)


# ============================================================
# MODEL
# ============================================================
def goggle(grow=0.0, drop=None):
    """Facial-interface opening (XZ sketch, centred): eye area plus the nose tongue below it.

    The foam has a gap at the bottom centre where the nose goes; the plug fills that gap,
    so the tongue runs from the arch top down to `drop` below the eye area.
    """
    drop = nose_drop if drop is None else drop
    w, h = face_w + 2 * grow, face_h + 2 * grow
    nw, top_r = nose_w + 2 * grow, nose_top_r + grow
    yc = -h / 2 + nose_h - nose_top_r            # arch centre (nose gap height above the eye-area bottom)
    y0 = -h / 2 - drop
    trap = [(-nw / 2, y0), (nw / 2, y0), (top_r, yc), (-top_r, yc)]
    return (
        cq.Sketch().rect(w, h).vertices().fillet(face_r + grow).reset()
        .push([(0, 0)]).polygon(trap + [trap[0]], mode="a").reset()
        .push([(0, yc)]).circle(top_r, mode="a")
        .clean()
    )


def build_head():
    body = (
        cq.Workplane("XY").workplane(offset=head_z0)
        .box(head_w, head_d, head_h, centered=(True, True, False))
        .edges("|Z").fillet(head_side_r)
        .faces(">Z").edges().fillet(head_top_r)
    )
    hub = cq.Workplane("XY").circle(hub_d / 2).extrude(head_z0 + 10)
    plug = (
        cq.Workplane("XZ", origin=(0, -head_d / 2 + 10, head_z0 + face_z))
        .placeSketch(goggle()).extrude(face_depth + 10)
    )
    head = body.union(hub).union(plug)
    bore = cq.Workplane("XY").circle((thread_major_d + thread_clear) / 2).extrude(thread_len + 1.5)
    cable = cq.Workplane("XY").circle(cable_d / 2).extrude(head_z0 + head_h)
    return head.cut(bore).cut(cable)


def build_base(stub=True):
    """stub=False leaves the thread off; base.py adds the real one."""
    plate = (
        cq.Workplane("XY").box(base_w, base_d, base_t, centered=(True, True, False))
        .edges("|Z").fillet(base_r).faces(">Z").edges().fillet(6)
    )
    taper = 90 - __import__("math").degrees(__import__("math").atan2(neck_h, (neck_d0 - post_d) / 2))
    neck = cq.Workplane("XY").workplane(offset=base_t - 1).circle(neck_d0 / 2).extrude(neck_h, taper=taper)
    post = cq.Workplane("XY").workplane(offset=base_t).circle(post_d / 2).extrude(shoulder_z - base_t)
    thread = cq.Workplane("XY").workplane(offset=shoulder_z).circle(thread_major_d / 2).extrude(thread_len)
    cable = cq.Workplane("XY").workplane(offset=base_t + 6).circle(cable_d / 2).extrude(shoulder_z + thread_len)
    body = plate.union(neck).union(post)
    return (body.union(thread) if stub else body).cut(cable)


if __name__ == "__main__":
    head, base = build_head(), build_base()
    for part, name in ((head, "vr_stand_head"), (base, "vr_stand_base")):
        cq.exporters.export(part, str(HERE / f"{name}.stl"), tolerance=0.01, angularTolerance=0.1)
        bb = part.val().BoundingBox()
        print(f"{name}: {bb.xlen:.1f} x {bb.ylen:.1f} x {bb.zlen:.1f} mm")
