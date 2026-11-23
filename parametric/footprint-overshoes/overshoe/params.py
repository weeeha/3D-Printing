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
    # galosh (v2); floor, relief and draft_deg above are shared
    clearance_g: float = 2.0
    wall_g: float = 2.5
    heel_h: float = 45.0
    side_h: float = 30.0
    toe_cap_f: float = 0.62
    lip_in: float = 3.0
    lip_band: float = 5.0
    cord_d: float = 4.0
    cord_z: float = 25.0
    cord_f: float = 0.14
    pitch: float = 1.0


P = Params()
