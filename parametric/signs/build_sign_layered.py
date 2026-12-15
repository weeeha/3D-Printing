# "No clankers" icon-panel sign, printed in STACKED colour layers:
# white base, then black, then yellow. Each colour owns its own height band, so the
# printer changes filament twice for the whole print instead of on every layer.
#
#   SIGNS_SVG=1 freecadcmd build_sign_layered.py    # 2D + SVG preview, seconds
#   freecadcmd build_sign_layered.py                # full 3D + 3MF
#
# LAYER STACK (face up, 0.2 mm layers)
#   z 0.0 - 3.0   white   whole plate                      15 layers
#   z 3.0 - 3.6   black   frame, rules, icon, text, and
#                         the full header band             3 layers
#   z 3.6 - 4.6   yellow  header band minus triangle and   5 layers
#                         letters, which show the black under it
#
# Rules the build checks:
#   * yellow sits only on black (anything else would be printed over air)
#   * every band thickness is a whole number of layers, so a colour change
#     always lands on a layer boundary
#
# Layout matches the "No clankers, icon panel" board on the Signs design canvas:
# CAUTION band, a black rule, then two white panels split by a black rule, a large
# prohibition roundel on the left and large narrow text on the right.

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__)) if "__file__" in dir() else os.getcwd()
sys.path.insert(0, HERE)

# Reuse the primitives from the colour script without running its build loop:
# it builds at import time, and SIGNS_ONLY with an unknown name makes that loop a no-op.
_only, _svg = os.environ.get("SIGNS_ONLY"), os.environ.get("SIGNS_SVG")
os.environ["SIGNS_ONLY"] = "__none__"
import build_signs_color as C  # noqa: E402
if _only is None:
    del os.environ["SIGNS_ONLY"]
else:
    os.environ["SIGNS_ONLY"] = _only

import FreeCAD as App  # noqa: E402
import Part  # noqa: E402

V = App.Vector

LAYER = 0.2
WHITE_T = float(os.environ.get("WHITE_T", "3.0"))    # base slab
BLACK_T = float(os.environ.get("BLACK_T", "0.6"))    # raised black art
YELLOW_T = float(os.environ.get("YELLOW_T", "1.0"))  # yellow over black: thick for opacity

PW, PH, IX, IY, IW, IH = C.PW, C.PH, C.IX, C.IY, C.IW, C.IH
BT = C.BORDER_T
HEAD_H = 46.0
PANEL_CAP = 16.0
NAME = "lsign_clankers_panel"
SWATCH = C.SWATCH


def fuse_all(fs):
    out = None
    for f in fs:
        out = f if out is None else out.fuse(f)
    return out


def board_triangle(x0, cy, h):
    """The safety-alert triangle exactly as the design board draws it (SVG viewBox
    115 x 100, stroke 10, round joins), box left edge x0, centred on cy, h tall.
    Returns (ring, mark) faces. C.alert_triangle is not used: its stem runs into the
    ring at the apex, so the "!" fused with the outline."""
    s = h / 100.0

    def P(u, v):
        return V(x0 + u * s, cy + (50.0 - v) * s, 0)

    def poly(pts):
        return Part.Face(Part.makePolygon([P(*p) for p in pts] + [P(*pts[0])]))

    tri = poly([(57.5, 6), (109, 94), (6, 94)])
    ring = tri.makeOffset2D(5 * s, join=0).cut(tri.makeOffset2D(-5 * s, join=2))
    stem = poly([(51.5, 34), (63.5, 34), (61, 68), (54, 68)])
    # the board's dot (cy 80, r 6.5) leaves 0.66 mm of yellow above the base, under
    # two 0.4 mm lines; nudged up and trimmed so every yellow gap is >= 1 mm
    dot = Part.Face(Part.Wire(Part.makeCircle(6.0 * s, P(57.5, 78.5), V(0, 0, 1))))
    return ring, stem.fuse(dot)


def compose():
    """Return (black_faces, yellow_faces, warnings) in plate millimetres."""
    warn = []
    black, yellow = [], []

    # frame on the plate edge
    black.append(C.rrect(0, 0, PW, PH, C.CORNER_R).cut(C.field_face()))

    # header: the whole band is black; yellow covers it except triangle and letters
    ytop = IY + IH
    ybot = ytop - HEAD_H
    band = C.rect(IX, ybot, IW, HEAD_H).common(C.field_face())
    black.append(band)

    # sizes and spacing copied from the board's c_header
    cap = HEAD_H * 0.52
    th = HEAD_H * 0.66 * 0.87            # triangle box height
    tw_ = th * 1.15                      # triangle box width
    gap = cap * 0.32
    word = "CAUTION"
    ww = C.tw(word, C.BOLD, cap)
    group = tw_ + gap + ww
    x0 = IX + (IW - group) / 2.0
    cy = ytop - HEAD_H / 2.0
    ring, mark = board_triangle(x0, cy, th)
    sep = ring.distToShape(mark)[0]
    if sep < 1.0:
        warn.append("'!' only %.2f mm from the triangle outline" % sep)
    knock = [ring, mark]
    knock += C.text_faces(word, C.BOLD, cap, x0 + tw_ + gap, cy - cap * 0.40)
    yellow.append(band.cut(fuse_all(knock)))

    # black rule under the header, then the body
    rule_top = ybot
    black.append(C.rect(IX, rule_top - BT, IW, BT))
    body_top = rule_top - BT
    body_bot = IY
    half = (IW - BT) / 2.0
    black.append(C.rect(IX + half, body_bot, BT, body_top - body_bot))

    # left panel: prohibition roundel, 96 mm across
    r = 48.0
    rcx = IX + half / 2.0
    rcy = (body_top + body_bot) / 2.0
    black.append(C.roundel(rcx, rcy, r, C.SYMBOLS["robot"](rcx, rcy, r * 0.88)))

    # right panel: three lines of narrow bold, caps-to-baseline centred
    lines = ["No clankers", "beyond this", "point."]
    lead = PANEL_CAP * 1.55
    tx = IX + half + BT + 9.0
    col = IX + IW - 6.0 - tx
    block = (len(lines) - 1) * lead + PANEL_CAP
    y = (body_top + body_bot) / 2.0 + block / 2.0 - PANEL_CAP
    for ln in lines:
        if C.tw(ln, C.NARROW, PANEL_CAP) > col + 1e-6:
            warn.append("'%s' overflows %.1f mm column" % (ln, col))
        black += C.text_faces(ln, C.NARROW, PANEL_CAP, tx, y)
        y -= lead
    return black, yellow, warn


def plate_outline_solid(z0, h):
    """Rounded plate footprint with the four holes, as a solid from z0 to z0 + h."""
    sol = C.rrect(0, 0, PW, PH, C.CORNER_R).extrude(V(0, 0, h)).translated(V(0, 0, z0))
    for hx in (C.HOLE_INSET, PW - C.HOLE_INSET):
        for hy in (C.HOLE_INSET, PH - C.HOLE_INSET):
            sol = sol.cut(Part.makeCylinder(C.HOLE_D / 2.0, h + 2, V(hx, hy, z0 - 1)))
    return sol


def to_svg(black, yellow):
    """Top view, traced from the same faces that get extruded."""
    def path(f):
        subs = []
        for w in f.Wires:
            pts = w.discretize(Deflection=0.12)
            d = "M %.2f %.2f " % (pts[0].x, PH - pts[0].y)
            d += " ".join("L %.2f %.2f" % (p.x, PH - p.y) for p in pts[1:])
            subs.append(d + " Z")
        return " ".join(subs)

    s = ['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 %g %g" role="img" '
         'aria-label="%s">' % (PW, PH, NAME),
         '<rect width="%g" height="%g" rx="%g" fill="%s"/>' % (PW, PH, C.CORNER_R, SWATCH["W"])]
    for shape, col in ((black, "K"), (yellow, "Y")):
        for f in shape.Faces:
            s.append('<path d="%s" fill="%s" fill-rule="evenodd"/>' % (path(f), SWATCH[col]))
    for hx in (C.HOLE_INSET, PW - C.HOLE_INSET):
        for hy in (C.HOLE_INSET, PH - C.HOLE_INSET):
            s.append('<circle cx="%g" cy="%g" r="%g" fill="#B9BCB7"/>' % (hx, PH - hy, C.HOLE_D / 2.0))
    s.append("</svg>")
    import io
    dst = os.path.join(HERE, NAME + ".svg")
    io.open(dst, "w", encoding="utf-8").write("\n".join(s))
    return dst


def name_3mf_objects(path, names):
    """FreeCAD writes unnamed objects (id 1, 2, 3). Name them in export order so the
    slicer's object list reads base_white / layer_black / layer_yellow."""
    import re
    import zipfile
    with zipfile.ZipFile(path) as z:
        items = [(i, z.read(i.filename)) for i in z.infolist()]
    out = []
    for info, data in items:
        if info.filename.endswith(".model"):
            s = data.decode("utf-8")
            for i, nm in enumerate(names, 1):
                s = re.sub(r'<object id="%d"(?![^>]*name=)' % i, '<object id="%d" name="%s"' % (i, nm), s, count=1)
            data = s.encode("utf-8")
        out.append((info, data))
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for info, data in out:
            z.writestr(info, data)


def build():
    for nm, t in (("WHITE_T", WHITE_T), ("BLACK_T", BLACK_T), ("YELLOW_T", YELLOW_T)):
        n = t / LAYER
        assert abs(n - round(n)) < 1e-6, "%s = %.2f is not a whole number of %.1f mm layers" % (nm, t, LAYER)

    bf, yf, warn = compose()
    black, yellow = fuse_all(bf), fuse_all(yf)

    # yellow must stand on black everywhere, or it would bridge over air
    unsupported = yellow.cut(black)
    if unsupported.Faces and unsupported.Area > 0.02:
        warn.append("yellow over no black: %.2f mm2" % unsupported.Area)
    bb = black.fuse(yellow).BoundBox
    if bb.XMin < -0.01 or bb.XMax > PW + 0.01 or bb.YMin < -0.01 or bb.YMax > PH + 0.01:
        warn.append("art exceeds plate: x %.1f..%.1f y %.1f..%.1f" % (bb.XMin, bb.XMax, bb.YMin, bb.YMax))

    to_svg(black, yellow)
    print("ART %s black=%.0f mm2 yellow=%.0f mm2 | %s"
          % (NAME, black.Area, yellow.Area, C.ascii_safe("  ".join(warn)) if warn else "clean"))
    if _svg:
        return

    import Mesh
    import MeshPart
    doc = App.newDocument(NAME)
    z1, z2 = WHITE_T, WHITE_T + BLACK_T
    parts = {
        "base_white": plate_outline_solid(0, WHITE_T),
        "layer_black": black.extrude(V(0, 0, BLACK_T)).translated(V(0, 0, z1))
                            .common(plate_outline_solid(z1, BLACK_T)),
        "layer_yellow": yellow.extrude(V(0, 0, YELLOW_T)).translated(V(0, 0, z2))
                              .common(plate_outline_solid(z2, YELLOW_T)),
    }
    meshes, vols = [], {}
    for nm, sol in parts.items():
        o = doc.addObject("Part::Feature", nm)
        o.Shape = sol.removeSplitter()
        vols[nm] = o.Shape.Volume
        merged = Mesh.Mesh()
        for s in (o.Shape.Solids or [o.Shape]):
            merged.addMesh(MeshPart.meshFromShape(Shape=s, LinearDeflection=0.06,
                                                  AngularDeflection=0.5, Relative=False))
        m = doc.addObject("Mesh::Feature", "m_" + nm)
        m.Mesh = merged
        meshes.append(m)
    doc.recompute()
    base = os.path.join(HERE, NAME)
    Mesh.export(meshes, base + ".3mf")
    name_3mf_objects(base + ".3mf", list(parts))
    doc.saveAs(base + ".FCStd")
    bad = [m.Name for m in meshes if not m.Mesh.isSolid() or m.Mesh.hasNonManifolds()]
    # PLA, 1.24 g/cm3, solid volume (the slicer's infill makes the white base lighter)
    print("    " + "  ".join("%s %.1f cm3 (%.0f g solid)" % (k, v / 1000, v / 1000 * 1.24)
                             for k, v in vols.items()))
    print("    parts=%d %s" % (len(meshes), "all watertight + manifold" if not bad else "PROBLEM: " + ", ".join(bad)))
    print("    colour changes: 2 (white->black at z %.1f, black->yellow at z %.1f)" % (z1, z2))


build()
print("DONE")
