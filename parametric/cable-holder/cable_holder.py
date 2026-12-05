"""Slide-on desk-edge cable holder for 2 or 3 cables, on an 18 mm tabletop.

The clamp is the same C-profile as the headphone holder
(../headphone-holder/headphone_holder.py): spine against the desk edge, top
and bottom jaws, a grip rib under the top jaw tip. Here the top jaw is
raised into a cable clip: round channels run across it, from the desk edge
onto the desk, so cables come up over the edge and their ends stay on the
desk. Each channel opens at the top through a slot slightly narrower than
the cable; press the cable in and it clicks into place.

Side profile (Y = into the desk, Z = up, desk underside at Z=0), extruded
along X (along the desk edge).

Print orientation: lying on its side, as the headphone holder, so every
layer holds the whole C-profile and the jaws flex along the layers. The far
side (X = width) goes on the bed, so the slots lean upwards as it builds.
That is why the slots lean 45 degrees and sit to one side of each channel
(one hook, no lip under the slot): every overhang stays at 45 degrees or
less and nothing starts in mid-air, so no supports are needed. With the X=0
side down, or with a centred slot, part of the clip would start in mid-air
(the slicer flags it as floating regions). The
`_print.stl` files are already laid down that way.

Material: PETG or PLA. Tested 2026-12-04: the 3-channel holder printed in
Bambu PLA Matte on the P1P (0.2 mm layers, 4 walls, 25% infill, no
supports, about 57 min and 33 g), fits the 18 mm desk and holds the cables
at opening = 3.8 mm. That slice is print/cable-holder/cable_holder_3_p1p_pla.gcode.3mf.

Outputs:
  cable_holder_2.stl / .step / _print.stl   two channels
  cable_holder_3.stl / .step / _print.stl   three channels
  cable_holder_gauge_print.stl  10 mm slice of the clip with 3.2 / 3.6 /
                                4.0 / 4.4 mm slots (1 to 4 notches on top),
                                printed flat on its cut face; print first and
                                press your cables in to pick `opening`
The clamp grip is unchanged from the headphone holder, so its fit test
(headphone_holder_fit_test_print.stl) still applies.
"""
import math
import sys

import cadquery as cq

# ============================================================
# PARAMETERS (mm)
# ============================================================
# Desk and clamp, same values as the headphone holder
desk_t = 18.0          # measured tabletop thickness
grip = 0.4             # how far the grip rib squeezes into the desk (interference)
jaw_t = 6.0            # bottom jaw thickness
spine_t = 6.0          # vertical back against the desk edge
top_len = 28.0         # top jaw reach onto the desk
bot_len = 45.0         # bottom jaw reach under the desk
desk_corner_r = 0.8    # inner corner round
rib_r = 1.5
rib_from_tip = 5.0
side_chamfer = 0.8     # edge break on the two flat side faces

# Cable clip (the raised top jaw)
clip_h = 14.0          # height of the clip above the desk top
cable_d = 6.0          # channel diameter; holds cables up to about 5.5 mm
opening = 3.8          # slot width; smaller grips harder
floor_t = 2.0          # material between the desk and each channel
pitch = 12.0           # channel centre to channel centre, along the desk edge
slot_angle = 45.0      # slot lean from vertical, towards -X (45 = limit for no supports)
margin_lean = 16.5     # X=0 side to the first channel centre (the slots lean this way)
margin_far = 8.0       # last channel centre to the far side
tip_trim = 1.2         # blunts the 45 degree hook tip at each slot opening
flare = 2.5            # depth of the 45 degree ramp at the desk-edge end of each channel

# Gauge
gauge_openings = [3.2, 3.6, 4.0, 4.4]
gauge_len = 10.0       # along the cable

variants = [2, 3]

STL = dict(tolerance=0.01, angularTolerance=0.1)

# ============================================================
# HELPERS
# ============================================================


def rounded_profile(pts):
    """Closed polygon [(y, z, r), ...] with corner radius r at each vertex,
    on the YZ plane. Same helper as the headphone holder."""
    n = len(pts)
    segs = []
    for i in range(n):
        p_prev, p, p_next = pts[i - 1], pts[i], pts[(i + 1) % n]
        y, z, r = p
        ax, az = p_prev[0] - y, p_prev[1] - z
        bx, bz = p_next[0] - y, p_next[1] - z
        la, lb = math.hypot(ax, az), math.hypot(bx, bz)
        ax, az, bx, bz = ax / la, az / la, bx / lb, bz / lb
        theta = math.acos(max(-1.0, min(1.0, ax * bx + az * bz)))
        if r <= 0:
            segs.append(((y, z), None, (y, z)))
            continue
        tan_len = r / math.tan(theta / 2)
        if tan_len > min(la, lb) / 2 + 1e-6:
            raise ValueError(f"corner radius {r} too big at ({y}, {z})")
        s = (y + ax * tan_len, z + az * tan_len)
        e = (y + bx * tan_len, z + bz * tan_len)
        mx, mz = ax + bx, az + bz
        lm = math.hypot(mx, mz)
        mx, mz = mx / lm, mz / lm
        d_center = r / math.sin(theta / 2)
        cx, cz = y + mx * d_center, z + mz * d_center
        segs.append((s, (cx - mx * r, cz - mz * r), e))

    wp = cq.Workplane("YZ").moveTo(*segs[0][2])
    for i in range(1, n + 1):
        s, mid, e = segs[i % n]
        wp = wp.lineTo(*s)
        if mid is not None:
            wp = wp.threePointArc(mid, e)
    return wp.close()


def prism_xz(points, y0, y1):
    """Polygon in the XZ plane [(x, z), ...] extruded from Y=y0 to Y=y1."""
    # XZ workplane: local x -> X, local y -> Z, normal -Y
    return (
        cq.Workplane("XZ", origin=(0, y1, 0))
        .polyline(points).close()
        .extrude(y1 - y0)
    )


def channel_cut(x, z, slot_w, top_z, y0, y1):
    """Channel along Y at (x, z) with a slot leaning towards -X (the print's
    up direction) up through top_z.

    The slot is offset across the channel: its lower wall is tangent to the
    channel, its upper wall is `slot_w` further over, so the clip is one hook
    over the cable. The slot covers the whole channel roof, so every face
    left over is at 45 degrees or less from vertical, and no part of the
    clip starts printing in mid-air (a centred slot leaves a lip under it
    that does)."""
    r = cable_d / 2
    channel = (
        cq.Workplane("XZ", origin=(0, y1, 0))
        .center(x, z).circle(r)
        .extrude(y1 - y0)
    )
    a = math.radians(slot_angle)
    ux, uz = -math.sin(a), math.cos(a)          # up the slot
    nx, nz = uz, -ux                            # across the slot
    lo = -r + 0.01                              # lower wall, tangent to the channel
    hi = lo + slot_w                            # upper wall, the hook
    length = (top_z - z + r) / uz + 2
    slot = prism_xz([
        (x + nx * lo, z + nz * lo),
        (x + nx * hi, z + nz * hi),
        (x + nx * hi + ux * length, z + nz * hi + uz * length),
        (x + nx * lo + ux * length, z + nz * lo + uz * length),
    ], y0, y1)
    # Trim the hook tip: where the slot's upper wall meets the top it makes a
    # 45 degree knife edge. Cut it square to the slot, `tip_trim` down.
    s_top = (top_z - z - nz * hi) / uz
    s0 = s_top - tip_trim / uz
    far = hi + 4.0
    trim = prism_xz([
        (x + nx * lo + ux * s0, z + nz * lo + uz * s0),
        (x + nx * far + ux * s0, z + nz * far + uz * s0),
        (x + nx * far + ux * (s0 + 6), z + nz * far + uz * (s0 + 6)),
        (x + nx * lo + ux * (s0 + 6), z + nz * lo + uz * (s0 + 6)),
    ], y0, y1)
    return channel.union(slot).union(trim)


def exit_flare(x, z, y_back):
    """45 degree ramp where the channel leaves the clip at the desk edge, so
    the cables bend down over a slope instead of a square edge."""
    d = flare
    return cq.Workplane("XY").add(cq.Solid.makeCylinder(
        cable_d / 2, 12.0,
        cq.Vector(x, y_back + d, z),
        cq.Vector(0, -1, -1),
    ))


def channel_xs(n):
    return [margin_lean + i * pitch for i in range(n)]


# ============================================================
# MODEL
# ============================================================
G = desk_t
top_z = G + clip_h
channel_z = G + floor_t + cable_d / 2

profile_pts = [
    (-spine_t, top_z, 5.0),         # outer top-back corner, cables bend over it
    (top_len, top_z, 2.0),          # clip front, top
    (top_len, G, 1.0),              # top jaw tip, underside
    (0.0, G, desk_corner_r),        # inner corner at desk top edge
    (0.0, 0.0, desk_corner_r),      # inner corner at desk bottom edge
    (bot_len, 0.0, 1.5),            # bottom jaw tip, top
    (bot_len, -jaw_t, 2.0),         # bottom jaw tip, underside
    (-spine_t, -jaw_t, 4.0),        # spine foot
]


def holder(n):
    width = margin_lean + (n - 1) * pitch + margin_far
    solid = rounded_profile(profile_pts).extrude(width)
    rib = (
        cq.Workplane("YZ")
        .center(top_len - rib_from_tip, G + rib_r - grip)
        .circle(rib_r)
        .extrude(width)
    )
    solid = solid.union(rib)
    solid = solid.faces("<X or >X").edges().chamfer(side_chamfer)
    for x in channel_xs(n):
        solid = solid.cut(channel_cut(x, channel_z, opening, top_z,
                                      -spine_t - 1, top_len + 1))
        solid = solid.cut(exit_flare(x, channel_z, -spine_t))
    return solid


def gauge():
    """A 10 mm slice of the clip only, one slot width per channel."""
    n = len(gauge_openings)
    width = margin_lean + (n - 1) * pitch + margin_far
    block = (
        cq.Workplane("XY")
        .box(width, gauge_len, clip_h, centered=False)
        .translate((0, 0, G))
        .edges("|Y").fillet(1.0)
    )
    for x, o in zip(channel_xs(n), gauge_openings):
        block = block.cut(channel_cut(x, channel_z, o, top_z, -1, gauge_len + 1))
    # one notch per 0.4 mm step on the far side, so the slots can be told apart
    for i, x in enumerate(channel_xs(n)):
        for j in range(i + 1):
            notch = (
                cq.Workplane("XY")
                .box(1.2, 1.0, 1.2)
                .translate((x - 1.5 * i + 3.0 * j, gauge_len, G + 0.6))
            )
            block = block.cut(notch)
    return block


# ============================================================
# EXPORT
# ============================================================
out = sys.argv[1] if len(sys.argv) > 1 else "."


def on_side(part):
    """Print orientation: the far side face (X = width) down on the bed,
    sitting at Z=0, so the build direction is model -X."""
    p = part.rotate((0, 0, 0), (0, 1, 0), 90)
    b = p.val().BoundingBox()
    return p.translate((-b.xmin, -b.ymin, -b.zmin))


for n in variants:
    part = holder(n)
    stem = f"{out}/cable_holder_{n}"
    cq.exporters.export(part, f"{stem}.stl", **STL)
    cq.exporters.export(part, f"{stem}.step")
    cq.exporters.export(on_side(part), f"{stem}_print.stl", **STL)
    bb = part.val().BoundingBox()
    print(f"cable_holder_{n}: bbox X{bb.xlen:.1f} Y{bb.ylen:.1f} Z{bb.zlen:.1f} mm")

g = gauge().rotate((0, 0, 0), (1, 0, 0), 90)   # cut face down, channels vertical
b = g.val().BoundingBox()
g = g.translate((-b.xmin, -b.ymin, -b.zmin))
cq.exporters.export(g, f"{out}/cable_holder_gauge_print.stl", **STL)

print(f"desk opening at grip rib: {desk_t - grip:.1f} mm (desk {desk_t} mm)")
print(f"clip stands {clip_h} mm above the desk; channel {cable_d} mm, slot {opening} mm")
