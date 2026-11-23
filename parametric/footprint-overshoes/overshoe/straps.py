"""Watch-band straps, peg, keeper and the fit coupon, as CadQuery solids.

Every part is exported lying flat: its largest face on z=0, the long axis along +X, the
width along Y. Anything that threads through a base slot (slot 4 x 32 mm) stays at most
SLOT_MAX_T thick and SLOT_MAX_W wide, which leaves clearance in the slot.
"""
from __future__ import annotations

from typing import Literal

import cadquery as cq

from .base import SLOT_H, SLOT_LEN
from .params import P

STRAP_T, PAD_T = 2.4, 1.2                      # strap, extra thickness of the shoe-side pad zone
HOLE_D, HOLE_PITCH, HOLE_COUNT = 4.2, 8.0, 10  # adjustment holes at the free end
PEG_HEAD_D, PEG_SHANK_D = 5.2, 3.8
PEG_HEAD_H, PEG_SHANK_H = 1.6, 3.0             # shank is longer than the strap it passes through
SLOT_MAX_T, SLOT_MAX_W = SLOT_H - 0.4, SLOT_LEN - 1.0     # 3.6 x 31 through a 4 x 32 slot
THREAD_END = 40.0                              # plain (no pad, no hole) lead-in at the threading end
PAD_START = 50.0
PAD_LEN = {"instep": 100.0, "heel": 70.0}
TAB_LEN, TAB_W, PEG_AT = 56.0, 24.0, 48.0      # peg tab: threads through the opposite slot
KEEPER_IN = (P.strap_width + 0.6, 2 * STRAP_T + 0.6)   # 30.6 x 5.4: strap plus its folded tail (two layers) with 0.6 play
SHOE_FACE = (0.0, 0.0, 1.0)                    # print-frame normal of the face that touches the shoe (the pad's face)
FOLD = 2 * (P.wall + 3.0)                      # tip hole to body peg: 14 mm of tape between them, enough to turn round on the outside of the wall
TIP_HOLE_X = 8.0                               # snap hole centre at the tip, from the threading end
BODY_PEG_X = TIP_HOLE_X + FOLD                 # snap peg on the body, FOLD further on
FOLD_FACE = (0.0, 0.0, 1.0)                    # the tip folds back toward +Z onto the body's +Z face, so the body peg stands on +Z
LUMP_MARGIN = 2.5                              # the pegged lump must be at least SLOT_H + this thick, or it can pull back through the slot
HOLE_END_MARGIN = 6.0                          # free end to the last hole's edge, at least
BLOCK_L, BLOCK_WALL_H, BLOCK_FOOT = 40.0, 20.0, 6.0   # slot block: wall section length and height, foot strip
KEEPER_WALL, KEEPER_H = 2.0, 6.0
COUPON_GAP = 6.0

strap_lengths: dict[str, float] = {"instep": 260.0, "heel": 220.0}


def _box(x0, y0, z0, x1, y1, z1) -> cq.Workplane:
    return cq.Workplane("XY").box(x1 - x0, y1 - y0, z1 - z0, centered=False).translate((x0, y0, z0))


def _cut_holes(wp: cq.Workplane, centres: list[tuple[float, float]], depth: float) -> cq.Workplane:
    for x, y in centres:
        wp = wp.cut(cq.Workplane("XY").workplane(offset=-1).center(x, y).circle(HOLE_D / 2).extrude(depth + 2))
    return wp


def _peg_at(x: float, y: float = 0.0) -> cq.Workplane:
    """Mushroom peg standing on the +Z (shoe-side) face of a part that is STRAP_T thick."""
    shank = cq.Workplane("XY").workplane(offset=STRAP_T - 0.01).center(x, y).circle(PEG_SHANK_D / 2).extrude(PEG_SHANK_H + 0.01)
    head = cq.Workplane("XY").workplane(offset=STRAP_T + PEG_SHANK_H).center(x, y).circle(PEG_HEAD_D / 2).extrude(PEG_HEAD_H)
    return shank.union(head)


def lump_thickness(strap_top: float, head_top: float) -> float:
    """Thickness of the pegged lump outside the slot: two tape layers (strap_top each) plus the peg
    head standing above the folded tip layer. Both heights come from the mesh, measured from the tape's bottom face."""
    return 2 * strap_top + (head_top - strap_top - strap_top)


def hole_centres(length: float, count: int = HOLE_COUNT) -> list[tuple[float, float]]:
    """Adjustment holes at HOLE_PITCH; the last hole's edge sits HOLE_END_MARGIN from the free end."""
    last = length - HOLE_END_MARGIN - HOLE_D / 2
    return [(last - (count - 1 - i) * HOLE_PITCH, 0.0) for i in range(count)]


def _anchored_flat(length: float, width: float, corner: float, pad: tuple[float, float] | None = None) -> cq.Workplane:
    """Flat tape with a rounded threading end and the stopper snap: a hole at the tip, a mushroom peg FOLD further on.

    The anchor is a STOPPER, not a wrap (FOLD is far too short to wrap the wall section above the slot).
    The tip is plain flat tape, so it threads out through the slot from the inside. Outside the wall it
    folds back on itself (toward +Z, FOLD_FACE) and its tip hole snaps over the body peg FOLD further on.
    The pegged lump (two tape layers plus the peg head standing above the tip, see lump_thickness) is much
    thicker than the 4 mm slot, so it cannot pull back through it.
    """
    body = _box(0, -width / 2, 0, length, width / 2, STRAP_T).edges("|Z and <X").fillet(corner)
    if pad:   # full width, on SHOE_FACE (+Z); pads start past the fillet, so nothing needs clipping
        body = body.union(_box(pad[0], -width / 2, STRAP_T, pad[1], width / 2, STRAP_T + PAD_T))
    body = _cut_holes(body, [(TIP_HOLE_X, 0.0)], STRAP_T)
    return body.union(_peg_at(BODY_PEG_X))


def build_strap(kind: Literal["instep", "heel"], length: float | None = None) -> cq.Workplane:
    """30 x 2.4 mm strap, flat, x=0 the threading end. Full-width pad (+1.2 mm) on the shoe face over the span that crosses the shoe."""
    if kind not in PAD_LEN:
        raise ValueError(f"unknown strap kind {kind!r}")
    length = strap_lengths[kind] if length is None else length
    pad = (PAD_START, PAD_START + PAD_LEN[kind])
    centres = hole_centres(length)
    if pad[1] > centres[0][0] - HOLE_D / 2:
        raise ValueError("strap too short for its pad zone")
    return _cut_holes(_anchored_flat(length, P.strap_width, 6.0, pad), centres, STRAP_T)


def build_peg() -> cq.Workplane:
    """Tab with the same fold-back anchor at x=0, and the main mushroom peg (5.2 head, 3.8 shank) near the free end."""
    return _anchored_flat(TAB_LEN, TAB_W, 5.0).union(_peg_at(PEG_AT))


def build_keeper() -> cq.Workplane:
    """Closed loop whose opening slides over the strap and its folded tail; printed as a ring (axis along Z)."""
    iw, ih = KEEPER_IN
    ow, oh = iw + 2 * KEEPER_WALL, ih + 2 * KEEPER_WALL
    outer = cq.Workplane("XY").rect(ow, oh).extrude(KEEPER_H).edges("|Z").fillet(1.5)
    return outer.cut(cq.Workplane("XY").workplane(offset=-1).rect(iw, ih).extrude(KEEPER_H + 2))


def _slot_block() -> cq.Workplane:
    """Wall section (BLOCK_L x BLOCK_WALL_H x P.wall) with exactly the base's slot, centred in it, plus a BLOCK_FOOT strip along one
    long edge to hold it by. Printed flat: the wall's thickness is Z, the slot is a through-hole."""
    plate = _box(0, 0, 0, BLOCK_L, BLOCK_WALL_H + BLOCK_FOOT, P.wall)
    slot = cq.Workplane("XY").workplane(offset=-1).center(BLOCK_L / 2, BLOCK_WALL_H / 2).rect(SLOT_LEN, SLOT_H).extrude(P.wall + 2)
    return plate.cut(slot)


def build_coupon() -> cq.Workplane:
    """First TPU print: a 60 mm strap piece (3 holes, one fold-back anchor), a peg tab (anchor + peg), one slot block.
    All flat, in 120 x 120 mm. The anchors snap-fit; the pad is left out to save grams."""
    piece = _cut_holes(_anchored_flat(60.0, P.strap_width, 6.0), hole_centres(60.0, 3), STRAP_T)
    top = P.strap_width
    peg = build_peg().translate((0, top + COUPON_GAP + TAB_W / 2, 0))
    block = _slot_block().translate((0, top + COUPON_GAP + TAB_W + COUPON_GAP, 0))
    return piece.translate((0, top / 2, 0)).union(peg).union(block)
