# Absurd Notice Signs — 256 × 200 mm, Bambu + AMS

Deadpan bureaucratic warning plaques. Two variants of the same three jokes:

| Variant | Script | Colours | Files |
|---|---|---|---|
| **ANSI colour** (current) | `build_signs_color.py` | 4 — white / black / yellow / blue | `csign_*.3mf` |
| Monochrome municipal notice | `build_signs.py` | 2 — cream / black | `sign_*.3mf` |

| Sign | Signal word | Pictogram | Content |
|---|---|---|---|
| `csign_airgap` | CAUTION (yellow) | crossed-out Wi-Fi | Do not connect this machine to the internet |
| `csign_clankers` | CAUTION (yellow) | crossed-out robot | No clankers allowed · max occupancy 0 |
| `csign_bilingual` | AVIS / NOTICE (blue) | crossed-out document | Reading this notice is prohibited (FR then EN) |

### Why AVIS comes first

This is a **Québec** sign, not a France one and not a federal-Ontario one. Under the
Charte de la langue française, French must be predominant on Québec signage, so the AVIS
panel leads and NOTICE follows. Two related conventions are baked into the copy:

- `100 $` — sign *after* the number, with a space. Not `$100`.
- `Amende : 100 $` — space before the colon, as French typography requires.
- Register is official rather than conversational: *« la lecture du présent avis »*, not
  *« de cette affiche »*.

## Geometry

- **256 × 200 × 4 mm.** Deliberately *not* 256 × 256 — the advertised 256³ volume is not
  usable for a flat footprint. A filament-cutter exclusion zone caps real full-width
  prints near **256 × 228 mm**, so a full square plate gets rejected by the slicer.
- **Flush colour inlay, 0.6 mm deep.** The plate carries pockets; each colour part fills
  them exactly, so the top face is flat with no fragile raised ridges.
- **0.6 mm is exactly 3 layers at 0.2 mm** — the colour change lands on a layer boundary
  rather than mid-layer. Keep `INLAY` an integer multiple of your layer height.
- Rounded corners R6, four Ø4.5 mm holes for M4 screws.
- Black keyline on the plate edge, no white rim: 3.2 mm on the colour signs, 2.2 mm on the
  two-tone ones. Its corners follow the R6 so the inlay never pokes past the rounded edge.

### The colour model

The plate is white, and art exists *only* where a pocket is cut. So **white costs no
filament slot** — a white symbol is the absence of coloured art, with the plate showing
through at full height. That is what keeps these inside a single 4-slot AMS.

Coloured regions must never overlap, or two parts would claim the same pocket. Separation
is therefore boolean subtraction, exactly like offset printing plates:

```
yellow band = band_rect − (triangle ∪ exclamation ∪ letters)
```

The build asserts this — any colour pair overlapping by more than 0.02 mm² is reported.

### Design rules borrowed from ANSI Z535 / ISO 7010

- The **safety-alert triangle** appears only on DANGER / WARNING / CAUTION. NOTICE never
  gets one, which is why the blue bilingual sign is triangle-free.
- All three signs are *prohibitions*, so every pictogram is an **ISO prohibition roundel**
  — ring plus 45° bar plus symbol — rather than a mandatory-action disc.
- Pictograms are built from primitives (arcs, sectors, ellipses, polygons), not traced
  artwork, so they scale with the layout.

## Printing with AMS

1. Import the `.3mf`. It contains **four objects** — `plate_white`, `art_black`,
   `art_yellow`, `art_blue` — already positioned in millimetres. The bilingual sign has
   no yellow, so it carries three.
2. Select all, assemble into a single object so they slice as one part group.
3. Assign a filament per part by name.
4. Layer height **0.2 mm** (see the inlay-depth note above).

The parts share coincident boundary surfaces with zero clearance. That is correct for
multi-material parts — do not add a gap.

### Warping

A 256 × 200 mm flat plate is close to the worst case for FDM: maximum leverage for corner
lift as the first layers cool. PLA or PETG rather than ABS/ASA, brim on, textured PEI
plate, enclosure door open for PLA.

## Stacked colour layers: `build_sign_layered.py`

The "No clankers" icon-panel sign (`lsign_clankers_panel.3mf`) is built a different
way, to cut filament changes. Each colour owns its own height band, printed face up:

| z (mm) | Colour | What | Layers @ 0.2 |
|---|---|---|---|
| 0.0 – 3.0 | white | whole plate | 15 |
| 3.0 – 3.6 | black | frame, rules, roundel, text, and the full header band | 3 |
| 3.6 – 4.6 | yellow | header band minus triangle and letters | 5 |

- **Two filament changes for the whole print**: white → black at z 3.0 and black →
  yellow at z 3.6. The flush inlay above changes colour on every one of its top layers,
  about 6 changes for a white / black / yellow sign.
- The triangle and CAUTION read as black because the yellow has holes there, so they
  sit 1.0 mm below the yellow surface. Body text and the roundel stand 0.6 mm proud of
  the white.
- The black under the yellow is not extra filament. In the inlay version the same
  volume is white plate; this only changes which spool it comes from.
- Yellow is 1.0 mm (5 layers) because yellow PLA is translucent and 0.6 mm over black
  looks muddy.
- Dark goes under light. Black → yellow is the expensive flush (dark to light) and
  white → black is cheap. Yellow under black would need hidden yellow under every
  black glyph, and its edges would show around the panel text.
- The build asserts that yellow stands on black everywhere (nothing printed over air)
  and that every band is a whole number of layers.
- The alert triangle is the board's own drawing (`board_triangle`), not
  `alert_triangle` from the colour script, whose "!" stem runs into the outline at the
  apex. The dot sits slightly higher and smaller than on the board so every yellow gap
  inside the triangle is at least 1 mm; the build warns if one drops below that.

**Ready to print:** `lsign_clankers_panel_P1S.gcode.3mf` is the sliced Bambu Studio
project (P1S, 0.4 nozzle, textured PEI, 0.2 mm, prime tower off, no brim: the sign fills
the bed width). Filament 1 white, 2 black, 3 yellow. Sliced 2026-12-11: 2 filament
changes, about 2 h 57 min, 131 g (107 white, 10 black, 13 yellow), under 1 g of purge.
Open it, map the three filaments to AMS slots, send. The prime tower has to stay off:
with it on, the slicer reports a tower and model conflict because the plate is full.

Printing by hand: import, keep the three parts as one object, assign filaments by part name
(`base_white`, `layer_black`, `layer_yellow`), 0.2 mm layers. With only two changes the
prime tower can be switched off. It also works without the AMS: add a pause at the
first black layer and at the first yellow layer, and swap the spool by hand.

## Editing

```bash
# 2D only + SVG previews. Seconds. Use this while iterating on copy.
SIGNS_SVG=1 /Applications/FreeCAD.app/Contents/Resources/bin/freecadcmd build_signs_color.py

# full 3D + 3MF. Minutes.
/Applications/FreeCAD.app/Contents/Resources/bin/freecadcmd build_signs_color.py
```

Copy lives in `sign_airgap` / `sign_clankers` / `sign_bilingual` at the bottom of the
script. `font_scale` per body tunes density.

### How the layout works, and what it refuses to do

- Glyph widths are measured **once** at a 10 mm reference height from wire bounding boxes.
  Outline advance is linear in size, so any other size is a multiplication — no
  re-measuring, and never the expensive face-making step. This is why the dry run is
  seconds rather than minutes.
- The footer is **anchored to the bottom edge and built upward**; the body then centres
  itself in whatever space remains. Pure top-down flow either piled dead space at the
  bottom or walked text off the plate — both happened before this changed.
- Headings, bullets and emphasis all wrap, bullets with a hanging indent. An unwrapped
  bullet once pushed art 7 mm past the right edge of the plate.
- Three checks report rather than silently degrade: **per-line column overflow**,
  **content taller than its region**, and a **bounding-box test of all fused art against
  the plate** — the last one catches overflow in any direction that per-line checks miss.
- `MIN_CAP = 4.5` mm is the printable floor for a 0.4 mm nozzle. Below roughly 1.2
  extrusion widths, thin strokes print patchy. Shorten copy rather than lowering it.

### Two environment traps worth knowing

- `freecadcmd` execs a script as a module named after the file, so `__name__` is **never**
  `"__main__"`. An `if __name__ == "__main__":` guard silently skips the entire script.
- Its embedded Python reports **US-ASCII** as the preferred encoding. `open(path, "w")`
  and `print()` both raise on non-ASCII, so SVG output is written with an explicit
  `encoding="utf-8"` and diagnostics pass through `ascii_safe()`. A warning containing a
  bullet character once crashed the run instead of reporting the problem it found.
  (`Part.makeWireString` itself handles Unicode fine — accents, curly quotes, `•`, `·`.)

`make_preview.py` traces the monochrome SVGs from the saved `.FCStd`; the colour script
emits its SVGs inline. Both trace the same geometry that gets extruded, so a preview
cannot drift from the print.

## Note on the parody

Fictional issuing bodies — *Bureau of Air-Gapped Appliances*, *Office of Organic
Occupancy*, *Ministry of Self-Reporting* — and no real municipal crest or wordmark. These
read as jokes rather than as counterfeit government or regulatory notices.
