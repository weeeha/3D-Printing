"""Stamp shape: the 2D ground-contact design of one stamp. Task 4 adds the builders."""
from __future__ import annotations

from dataclasses import dataclass

from shapely.geometry import MultiPolygon

from .outline import Side


@dataclass(frozen=True)
class StampShape:
    name: str                 # "reversed", "raptor", "bear", "tiger", "barefoot"
    side: Side
    relief: MultiPolygon      # ground-contact face, before draft
    claws: MultiPolygon       # wedge marks, part of relief, may be empty
    may_overhang: float       # mm the relief may pass the base outline (raptor 40, others 0)
    lug_depth: float = 0.0    # mm, tread lug height (reversed steps only)
