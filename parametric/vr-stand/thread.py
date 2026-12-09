"""The Droid post thread, as Manifold solids in world axes (post axis = Z through x=y=0, desk z=0).

Measured from Nick's Droid 3MF on 2026-12-08 (dimensions only, no mesh copied):
  single start, right hand, pitch 3.33, major Ø42.5, minor Ø40.0, crest and root flats ~0.5,
  thread from z = 208 (shoulder) to 229.5. Crest phase: at angle 0 (+X) a crest sits at z = 210.5,
  and it climbs counter-clockwise seen from above (z = 210.5 + 3.33 * angle / 360).
Matching the phase means a part screwed down to the shoulder ends at a known angle:
the cradle faces forward on the Droid body and on our own base.
"""
import manifold3d as mf
import numpy as np

pitch = 3.33
r_major = 42.5 / 2
r_minor = 40.0 / 2
flat = 0.5               # crest and root flat width, mm along Z
crest_z0 = 210.5         # crest height at angle 0
shoulder_z = 208.0
length = 21.5

clear_r = 0.40           # mm radial play in the printed nut
clear_ax = 0.70          # mm extra crest flat width in the nut (axial play; checked against the Droid post)


def _profile(u, r_maj, r_min, crest):
    """Radius at signed phase u (mm along Z from a crest centre), trapezoid thread."""
    u = np.abs((u + pitch / 2) % pitch - pitch / 2)
    flank = (pitch - crest - flat) / 2
    t = np.clip((u - crest / 2) / flank, 0, 1)
    return r_maj - t * (r_maj - r_min)


def _section(z_ref, r_maj, r_min, crest, n=360):
    a = np.radians(np.arange(n) * 360 / n)
    zc = crest_z0 + pitch * np.degrees(a) / 360          # crest height at each angle
    r = _profile(z_ref - zc, r_maj, r_min, crest)
    return mf.CrossSection([np.stack([r * np.cos(a), r * np.sin(a)], 1).tolist()])


def _helix(z0, z1, r_maj, r_min, crest):
    """Extrude the cross-section at z0 with a twist: one pitch up = one full turn CCW."""
    h = z1 - z0
    sec = _section(z0, r_maj, r_min, crest)
    twist = 360.0 * h / pitch
    # Positive twist turns the top CCW seen from above (checked against the Droid post crests).
    return mf.Manifold.extrude(sec, h, n_divisions=int(h / 0.1), twist_degrees=twist).translate((0, 0, z0))


def male(z0=shoulder_z, z1=shoulder_z + length):
    return _helix(z0, z1, r_major, r_minor, flat)


def nut_cutter(z0=shoulder_z - 1.0, z1=shoulder_z + length + 1.5):
    """Remove this from a hub to make the matching female thread, with print play and a lead-in."""
    core = _helix(z0, z1, r_major + clear_r, r_minor + clear_r, flat + clear_ax)
    lead = mf.Manifold.cylinder(2.0, r_major + clear_r + 1.2, r_minor + clear_r, circular_segments=128).translate((0, 0, z0))
    return core + lead
