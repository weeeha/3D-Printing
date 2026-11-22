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

STRAP_T, PAD_T, PAD_W = 2.4, 1.2, 6.0          # strap, extra thickness of the shoe-side pad zone, pad width
HOLE_D, HOLE_PITCH, HOLE_COUNT = 4.2, 8.0, 10  # holes sit over the last 80 mm
HOLE_ZONE = 80.0
PEG_HEAD_D, PEG_SHANK_D = 5.2, 3.8
PEG_HEAD_H, PEG_SHANK_H = 1.6, 3.0             # shank is longer than the strap it passes through
SLOT_MAX_T, SLOT_MAX_W = SLOT_H - 0.4, SLOT_LEN - 1.0     # 3.6 x 31 through a 4 x 32 slot
THREAD_END = 40.0                              # plain (no pad, no hole) lead-in at the threading end
PAD_START = 50.0
PAD_LEN = {"instep": 100.0, "heel": 70.0}
TAB_LEN, TAB_W, PEG_AT = 56.0, 24.0, 48.0      # peg tab: threads through the opposite slot
KEEPER_IN = (30.6, 3.0)                        # inner opening, slides over a 30 x 2.4 strap
KEEPER_WALL, KEEPER_H = 2.0, 6.0
COUPON_GAP = 6.0

strap_lengths: dict[str, float] = {"instep": 260.0, "heel": 220.0}


def _box(x0, y0, z0, x1, y1, z1) -> cq.Workplane:
    return cq.Workplane("XY").box(x1 - x0, y1 - y0, z1 - z0, centered=False).translate((x0, y0, z0))


def _holes(wp: cq.Workplane, centres: list[tuple[float, float]], depth: float) -> cq.Workplane:
    for x, y in centres:
        wp = wp.cut(cq.Workplane("XY").workplane(offset=-1).center(x, y).circle(HOLE_D / 2).extrude(depth + 2))
    return wp


def _strap_piece(length: float, centres, pad: tuple[float, float] | None, width: float = P.strap_width) -> cq.Workplane:
    body = _box(0, -width / 2, 0, length, width / 2, STRAP_T)
    body = body.edges("|Z and <X").fillet(6.0)        # rounded lead-in for threading
    if pad:
        body = body.union(_box(pad[0], width / 2 - PAD_W, STRAP_T, pad[1], width / 2, STRAP_T + PAD_T))
    return _holes(body, centres, STRAP_T)


def build_strap(kind: Literal["instep", "heel"], length: float | None = None) -> cq.Workplane:
    """30 x 2.4 mm strap, flat. x=0 is the threading end. Pad zone: 6 mm wide, +1.2 mm, on the shoe side (top)."""
    if kind not in PAD_LEN:
        raise ValueError(f"unknown strap kind {kind!r}")
    length = strap_lengths[kind] if length is None else length
    first = length - HOLE_ZONE + (HOLE_ZONE - (HOLE_COUNT - 1) * HOLE_PITCH) / 2   # 10 holes centred in the last 80 mm
    centres = [(first + i * HOLE_PITCH, 0.0) for i in range(HOLE_COUNT)]
    pad = (PAD_START, PAD_START + PAD_LEN[kind])
    if pad[1] > length - HOLE_ZONE:
        raise ValueError("strap too short for its pad zone")
    return _strap_piece(length, centres, pad)


def build_peg() -> cq.Workplane:
    """Mushroom peg (4 mm class: 5.2 head, 3.8 shank) on a tab. The plain end of the tab threads through the slot."""
    tab = _box(0, -TAB_W / 2, 0, TAB_LEN, TAB_W / 2, STRAP_T).edges("|Z and <X").fillet(5.0)
    shank = cq.Workplane("XY").workplane(offset=STRAP_T - 0.01).center(PEG_AT, 0).circle(PEG_SHANK_D / 2).extrude(PEG_SHANK_H + 0.01)
    head = cq.Workplane("XY").workplane(offset=STRAP_T + PEG_SHANK_H).center(PEG_AT, 0).circle(PEG_HEAD_D / 2).extrude(PEG_HEAD_H)
    return tab.union(shank).union(head)


def build_keeper() -> cq.Workplane:
    """Closed loop whose 30.6 x 3.0 opening slides over the strap; printed as a ring (axis along Z)."""
    iw, ih = KEEPER_IN
    ow, oh = iw + 2 * KEEPER_WALL, ih + 2 * KEEPER_WALL
    outer = cq.Workplane("XY").rect(ow, oh).extrude(KEEPER_H).edges("|Z").fillet(1.5)
    return outer.cut(cq.Workplane("XY").workplane(offset=-1).rect(iw, ih).extrude(KEEPER_H + 2))


def _slot_block() -> cq.Workplane:
    """A 4 mm wall section (40 x 20) with exactly the base's slot, plus a 6 mm foot to hold it. Lies flat, slot through Z."""
    plate = _box(0, 0, 0, 40.0, 26.0, P.wall)
    slot = cq.Workplane("XY").workplane(offset=-1).center(20.0, 10.0).rect(SLOT_LEN, SLOT_H).extrude(P.wall + 2)
    return plate.cut(slot)


def build_coupon() -> cq.Workplane:
    """First TPU print: a 60 mm strap piece (4 holes, short pad), one peg with tab, one slot block. All flat, in 120 x 120 mm."""
    holes = [(32.0 + i * HOLE_PITCH, 0.0) for i in range(4)]
    piece = _strap_piece(60.0, holes, (4.0, 24.0))
    y = P.strap_width                    # the strap piece fills y = 0..30 once shifted by half its width
    peg = build_peg().translate((0, y + COUPON_GAP + TAB_W / 2, 0))
    block = _slot_block().translate((0, y + COUPON_GAP + TAB_W + COUPON_GAP, 0))
    return piece.translate((0, y / 2, 0)).union(peg).union(block)
