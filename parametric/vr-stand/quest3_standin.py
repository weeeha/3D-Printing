"""Meta Quest 3 stand-in for renders only (not printed).

Overall size from Meta's published spec: 184 x 160 x 98 mm (W x D x H), 515 g.
Everything inside that box (foam ring, opening, strap path) is an ESTIMATE until
Nick measures his headset. Built in the head's frame: the foam's face edge sits on
the head's front face, centred on the face plug.
"""
import cadquery as cq

import vr_stand as vs

body_w = 184.0       # mm, Meta spec
body_h = 98.0        # mm, Meta spec
body_d = 95.0        # mm visor front to foam mount (estimate)
foam_d = 22.0        # mm foam ring depth (estimate)
foam_w = 172.0       # mm foam outer width (estimate)
foam_h = 96.0        # mm foam outer height (estimate)
strap_h = 24.0       # mm band height
strap_t = 5.0        # mm band thickness


def build(head_front_y, plug_z):
    """Return (body, foam, strap) placed in world coordinates."""
    y_face = head_front_y                     # foam touches the head here
    y_mount = y_face - foam_d                 # foam meets the plastic body
    foam_outer = cq.Sketch().rect(foam_w, foam_h).vertices().fillet(34)
    foam = (
        cq.Workplane("XZ", origin=(0, y_face, plug_z)).placeSketch(foam_outer).extrude(foam_d)
        .cut(cq.Workplane("XZ", origin=(0, y_face + 1, plug_z)).placeSketch(vs.goggle(grow=1.0, drop=foam_h)).extrude(foam_d + 2))
    )
    body = (
        cq.Workplane("XY", origin=(0, y_mount - body_d / 2, plug_z - body_h / 2))
        .box(body_w, body_d, body_h, centered=(True, True, False))
        .edges("|Z").fillet(30).edges("|X").fillet(18)
    )
    # strap: a rounded loop from the headset sides around the back of the head
    y_back = vs.head_d / 2 + 4
    y_front = y_mount - 40
    loop_w, loop_d = body_w - 10, y_back - y_front
    cy = (y_back + y_front) / 2
    outer = cq.Sketch().rect(loop_w, loop_d).vertices().fillet(72)
    inner = cq.Sketch().rect(loop_w - 2 * strap_t, loop_d - 2 * strap_t).vertices().fillet(72 - strap_t)
    strap = (
        cq.Workplane("XY", origin=(0, cy, plug_z - strap_h / 2)).placeSketch(outer).extrude(strap_h)
        .cut(cq.Workplane("XY", origin=(0, cy, plug_z - strap_h / 2 - 1)).placeSketch(inner).extrude(strap_h + 2))
        .cut(body)
    )
    return body, foam, strap
