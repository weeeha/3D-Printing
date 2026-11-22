"""Every number from the design spec, in one frozen dataclass (mm unless noted)."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Params:
    floor: float = 8.0
    clearance: float = 3.0
    toe_bumper: float = 15.0
    heel_cup: float = 35.0
    wall: float = 4.0
    stamp_total: float = 25.0
    carrier: float = 8.0
    relief: float = 17.0
    draft_deg: float = 12.0
    min_feature: float = 3.0
    min_pad: float = 20.0
    min_gap: float = 10.0
    bolt: float = 5.0
    bolt_spacing_y: float = 50.0
    strap_width: float = 30.0
    p1s_bed: float = 256.0
    chiron_bed: float = 400.0
    bed_margin: float = 5.0


P = Params()
