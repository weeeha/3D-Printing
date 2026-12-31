# Block-stack tower (61 separate blocks)

A 3D version of Nick's drawing of a wobbly tower of stacked blocks (after xkcd #2347
"Dependency", Randall Munroe, CC BY-NC 2.5: fine for personal prints, not for sale
without permission). Every block is its own STL, and they stack by gravity alone.

**Style chosen (2026-12-19): D, real blocks with a hand-drawn wobble with rounded
corners and edges.** Each block is roughly as deep as it is wide
(0.85 × width, capped at 70 mm). Side faces lean a little like the drawn lines, but
every top and bottom stays a flat plane so the stack sits true.

- **Rounded corners and edges**: radius 25% of the block's smallest side (42% for the
  cushion-shaped pieces), capped at 6 mm.
- **Plain grey**: no surface texture or modelled holes; print every block in one grey
  (the tiny load-bearing post can still go in a contrasting colour).

## Size

- 0.5 mm per drawing pixel: tower **245.5 mm tall**, 143 mm wide, 70 mm deep.
- No dimension under 4 mm (the thinnest posts were thickened from the drawing).
- Largest single part: the 143 × 70 mm base slab. Everything fits a 256 mm bed.

## The tiny block

`04_nebraska.stl` is load-bearing. The big slab above it rests on the round cushion on
the left and on this post on the right; take the post out and it tips. It is exactly
as tall as the pad + cushion stack beside it. Print it in a contrasting colour.

## Files

| Path | What |
|---|---|
| `block_tower.py` | Generator. Traced layout in drawing pixels, stack solver, styles. |
| `verify.py` | Checks every part is watertight, rests on something and won't tip. |
| `stl/NN_name.stl` | One part each, already on its own bottom face: no supports needed. |
| `stl/assembly.stl` | All parts in place, for viewing only. |
| `stl/parts.json` | Each part's size and position (x = left-right, z = height, mm). |

The STLs are generated, not committed (this repo ignores `*.stl` outside LFS paths).
Run `python block_tower.py` to make them, or grab `block-tower-stl.zip` and the
preview PNGs from the project files under `block-tower/`.

## Rebuild

```
pip install trimesh manifold3d
python block_tower.py                       # style D, writes stl/
python verify.py
python block_tower.py --style relief --wobble 0 --out build/relief   # option A
python block_tower.py --edges round --wobble 0 --out build/soft      # option C
python block_tower.py --scale 0.6 --out build/bigger                 # 295 mm tall
```

The wobble is seeded (`seed=7`), so rebuilding gives the same parts.

## Assembly

Stack from the bottom, using `assembly.stl` or the preview as the map. All blocks
are centred front to back. For a display piece that gets bumped, a dot of museum
putty or glue on the upper small parts keeps them put.

## Collapsed version

`collapse.py` pulls the tiny post out and lets MuJoCo knock the tower down, using the
same 61 blocks (convex, so the collision shapes are exact). To make it actually fall
rather than just sag, everything above the slab starts tipping over, friction is low
for the first 1.5 s and then grippy so the pile settles, and any block that skids past
110 mm is dropped back onto the heap so it fits the bed.

Four previewed presets: `toppled`, `heap`, `rubble`, `spread`. **Nick chose `spread`**
(2026-12-20, "exactly this version"; he had picked `heap` first). The simulation is
deterministic, so the same preset always gives the same pile.

```
pip install mujoco
python collapse.py                 # spread preset -> collapsed/
python collapse.py --preset heap
```

Output in `collapsed/`:

- `collapsed_heap.stl` is the print: one fused, watertight piece. At full size the
  `spread` pile is 251 × 263 mm, too big for the bed, so it is turned 167.5° and
  scaled to **93%**, giving **228 × 239 × 73 mm**. Put the 228 mm side across the
  filament-cutter axis. Each block is swept 0.5 mm down so resting contacts overlap and
  the bottom is cut flat. **No ground plate** (Nick: just print the blocks), so it is one
  main pile plus 23 small loose bits, all sitting flat on the bed. The tilted blocks
  overhang, so print with tree supports. `fuse(rest, plate=1.2)` adds a plate back.
- `collapsed_heap_fullsize.stl` is the same pile at 100%, for a bigger printer.
- `NN_name.stl` holds each block (full size) in its resting pose, if you want to rebuild
  the pile from loose parts.

### Museum render

`museum_render.py` puts the pile on a white plinth in a grey gallery with a warm
overhead spot and a wall-style label, and renders it with Blender Cycles:

```
blender -b -P museum_render.py -- collapsed museum.png 384 1600 1100
```

Ubuntu's Blender build has no OpenImageDenoise, so the script uses adaptive sampling
instead (about 2.5 minutes on 4 cores at those settings).

### Life-size installation render

`installation_render.py` shows the collapsed pile as real cast-concrete blocks lying
straight on a gallery floor (no plinth), scaled 20× so the pile is about 5 × 5 m and
1.6 m tall, with a bench for scale. The concrete surface (mottling, grit, air holes) is
a render-only material; the printed parts stay plain grey.

```
blender -b -P installation_render.py -- collapsed installation.png 256 1600 1000 [scale]
```

About 8 minutes on 4 cores at those settings.
