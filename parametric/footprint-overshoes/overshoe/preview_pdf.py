"""1:1 paper template: outlines tiled on US Letter sheets.

Everything is drawn in absolute page coordinates (1 mm = 72/25.4 pt, no scale transform), so a
100 mm check square on every sheet shows at once whether the printer scaled the page.
"""
from __future__ import annotations

import math
from pathlib import Path

from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas
from shapely.geometry import LineString, MultiPolygon, Polygon, box as sbox
from shapely.ops import unary_union

from .outline import PLACEHOLDERS

MM = 72.0 / 25.4
MARGIN = 16.0         # mm border all round: cut marks and labels live in it, at least 8 mm from every paper edge
TEXT_EDGE = 10.0      # mm from the bottom edge to the label baseline
CHECK = 100.0         # mm, the check square
PAD = 5.0             # mm of paper around the drawing
MARK = 5.0            # mm, length of each cut-mark stroke
COLOURS = [(0, 0, 0), (0.1, 0.3, 0.8), (0.8, 0.1, 0.1), (0.1, 0.55, 0.2), (0.6, 0.35, 0.0)]
LABEL = "print at 100% / actual size"


def _polys(geom) -> list[Polygon]:
    if isinstance(geom, Polygon):
        return [geom]
    return [g for g in getattr(geom, "geoms", []) if isinstance(g, Polygon)]


CHECK_CLEAR = 3.0     # mm the check square keeps from every drawn path


def _rings(outlines) -> list[LineString]:
    return [LineString(r.coords) for g in outlines.values() for poly in _polys(g)
            for r in [poly.exterior, *poly.interiors]]


def place_check_square(rings: list[LineString], x0: float, y0: float, w: float, h: float):
    """Pick the corner of the printable area (x0, y0 = its lower left, world mm) for the 100 mm check square.

    Tries top-left, top-right, bottom-left, bottom-right and takes the first where the square, grown
    by CHECK_CLEAR, meets no drawn path. If none is free, takes the corner with the least path length
    under the square. Returns (left, bottom in world mm, free).
    """
    area = sbox(x0, y0, x0 + w, y0 + h)
    paths = unary_union([r.intersection(area) for r in rings]) if rings else None
    corners = [(x0, y0 + h - CHECK), (x0 + w - CHECK, y0 + h - CHECK), (x0, y0), (x0 + w - CHECK, y0)]
    best = None
    for left, bottom in corners:
        zone = sbox(left, bottom, left + CHECK, bottom + CHECK).buffer(CHECK_CLEAR)
        used = 0.0 if paths is None or paths.is_empty else paths.intersection(zone).length
        if used == 0.0:
            return left, bottom, True
        if best is None or used < best[0]:
            best = (used, left, bottom)
    return best[1], best[2], False


def _grid(width: float, height: float, w: float, h: float, overlap: float) -> tuple[int, int]:
    nx = max(1, math.ceil((width - overlap) / (w - overlap)))
    ny = max(1, math.ceil((height - overlap) / (h - overlap)))
    return nx, ny


def tile_pdf(outlines: dict[str, Polygon | MultiPolygon], path: Path, page=letter, overlap: float = 10.0,
             placeholder: bool | None = None, foot: str = "") -> int:
    """Draw every outline at 1:1 in one shared frame, tiled over `page` sheets. Returns the page count.

    `placeholder` forces (or suppresses) the big PLACEHOLDER mark; by default it is on when any
    outline is registered in `outline.PLACEHOLDERS`. `foot` ("RIGHT foot") is printed in every sheet's label.
    Every sheet carries a 100 mm check square in a corner free of drawn paths.
    """
    if placeholder is None:
        placeholder = any(g in PLACEHOLDERS for g in outlines.values() if isinstance(g, Polygon))
    minx = min(g.bounds[0] for g in outlines.values()) - PAD
    miny = min(g.bounds[1] for g in outlines.values()) - PAD
    maxx = max(g.bounds[2] for g in outlines.values()) + PAD
    maxy = max(g.bounds[3] for g in outlines.values()) + PAD
    width, height = maxx - minx, maxy - miny

    # portrait or landscape, whichever needs fewer sheets (portrait on a tie)
    pw, ph = page[0] / MM, page[1] / MM
    best = None
    for pwid, phei in ((pw, ph), (ph, pw)):
        w, h = pwid - 2 * MARGIN, phei - 2 * MARGIN
        nx, ny = _grid(width, height, w, h, overlap)
        if best is None or nx * ny < best[0] * best[1]:
            best = (nx, ny, pwid, phei, w, h)
    nx, ny, pwid, phei, w, h = best
    sheet = (pwid * MM, phei * MM)
    top = maxy                       # row 1 is the top of the drawing
    rings = _rings(outlines)

    c = canvas.Canvas(str(path), pagesize=sheet)
    c.setTitle("Footprint overshoes: 1:1 outlines")
    for r in range(ny):
        for col in range(nx):
            x0 = minx + col * (w - overlap)               # world x at the printable area's left edge
            y1 = top - r * (h - overlap)                  # world y at its top edge

            def px(x): return (MARGIN + (x - x0)) * MM
            def py(y): return (MARGIN + h - (y1 - y)) * MM

            c.saveState()
            clip = c.beginPath()
            clip.rect(MARGIN * MM, MARGIN * MM, w * MM, h * MM)
            c.clipPath(clip, stroke=0, fill=0)
            for k, (name, geom) in enumerate(outlines.items()):
                c.setStrokeColorRGB(*COLOURS[k % len(COLOURS)])
                c.setLineWidth(0.9)
                for poly in _polys(geom):
                    for ring in [poly.exterior, *poly.interiors]:
                        pts = list(ring.coords)
                        p = c.beginPath()
                        p.moveTo(px(pts[0][0]), py(pts[0][1]))
                        for x, y in pts[1:]:
                            p.lineTo(px(x), py(y))
                        p.close()
                        c.drawPath(p, stroke=1, fill=0)
            c.restoreState()

            # check square in the first corner of the printable area that no path touches
            sx, sy, free = place_check_square(rings, x0, y1 - h, w, h)
            shade = 0.35 if free else 0.65
            c.setStrokeColorRGB(shade, shade, shade)
            c.setLineWidth(0.6)
            if not free:
                c.setDash(4, 3)       # no corner is free: dashed and light, so it reads as a guide, not a drawn line
            c.rect(px(sx), py(sy), CHECK * MM, CHECK * MM, stroke=1, fill=0)
            c.setDash()
            c.setFont("Helvetica", 7)
            c.setFillColorRGB(shade, shade, shade)
            c.drawString(px(sx + 3), py(sy + CHECK - 5), "check square: 100 x 100 mm, measure it")

            # cut marks at the corners of the printable area
            c.setStrokeColorRGB(0, 0, 0)
            c.setLineWidth(0.4)
            for cx, cy, dx, dy in ((MARGIN, MARGIN, -1, -1), (MARGIN + w, MARGIN, 1, -1),
                                   (MARGIN, MARGIN + h, -1, 1), (MARGIN + w, MARGIN + h, 1, 1)):
                c.line(cx * MM, cy * MM, (cx + dx * MARK) * MM, cy * MM)
                c.line(cx * MM, cy * MM, cx * MM, (cy + dy * MARK) * MM)

            # legend and label in the border
            c.setFont("Helvetica", 7)
            for k, name in enumerate(outlines):
                c.setFillColorRGB(*COLOURS[k % len(COLOURS)])
                c.drawString((MARGIN + 28 * k) * MM + 6, (MARGIN + h + 3) * MM, name[:22])
            c.setFillColorRGB(0, 0, 0)
            c.drawString((MARGIN + 6) * MM, TEXT_EDGE * MM,
                         f"{foot + '  |  ' if foot else ''}row {r + 1} of {ny}, column {col + 1} of {nx}  |  {LABEL}  |  "
                         f"overlap {overlap:g} mm, cut on the marks")

            if placeholder:
                c.saveState()
                c.setFillColorRGB(0.85, 0.1, 0.1, alpha=0.35)
                c.setFont("Helvetica-Bold", 60)
                c.translate(sheet[0] / 2, sheet[1] / 2)
                c.rotate(35)
                c.drawCentredString(0, 0, "PLACEHOLDER")
                c.restoreState()
            c.showPage()
    c.save()
    return nx * ny
