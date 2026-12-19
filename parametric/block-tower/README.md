# Block-stack tower (61 separate blocks)

A 3D version of Nick's drawing of a wobbly tower of stacked blocks (after xkcd #2347
"Dependency", Randall Munroe, CC BY-NC 2.5: fine for personal prints, not for sale
without permission). Every block is its own STL, and they stack by gravity alone.

**Style chosen (2026-12-19): D, real blocks with a hand-drawn wobble, then rounded
and given a concrete texture.** Each block is roughly as deep as it is wide
(0.85 × width, capped at 70 mm). Side faces lean a little like the drawn lines, but
every top and bottom stays a flat plane so the stack sits true.

- **Rounded corners and edges**: radius 25% of the block's smallest side (42% for the
  cushion-shaped pieces), capped at 6 mm.
- **Concrete texture**: soft lumps (0.3 mm) plus small air-hole pits (0.5 mm deep,
  about one per 20 mm²) on the sides and rounded edges. It only cuts inward and leaves
  the flat top and bottom smooth, so sizes and stacking contacts don't change.
  `--no-texture` turns it off.
- **Colours**: three close concrete greys (light `#cfccc6`, mid `#b3b1ac`, warm
  `#bdb6aa`), one per block, listed as `colour` in `parts.json`.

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
| `stl/NN_name.stl` | One part each, already on its own bottom face: no supports needed. About 1 mm triangles for the texture (largest part ~3 MB). |
| `stl/assembly.stl` | All parts in place, for viewing only. |
| `stl/parts.json` | Each part's size and position (x = left-right, z = height, mm). |

The STLs are generated, not committed (this repo ignores `*.stl` outside LFS paths).
Run `python block_tower.py` to make them, or grab `block-tower-stl.zip` and the
preview PNGs from the project files under `block-tower/`.

## Rebuild

```
pip install trimesh manifold3d scipy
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
