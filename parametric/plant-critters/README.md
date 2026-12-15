# Plant critters

Little printed animals to live on the house plants: monkeys that hang under a
branch, birds that sit on (or swing under) a branch, and a hen with four chicks
for a shelf or a pot rim. Soft, chunky, toy-like shapes, built in code
(`critters.py`) from blended spheres and tubes, so sizes and poses are easy to change.

![everything on one branch](preview/all_on_branch.png)

![hen and chicks](preview/chicken_family.png)

## Pieces

Print files are in [`print/plant-critters/`](../../print/plant-critters/).

| Piece | How it holds on | Size (W x D x H mm) | Files |
|---|---|---|---|
| Monkey, hanging by both hands | open hand-hooks over the branch | 24 x 27 x 66 | `monkey_hang_S/L` |
| Monkey, one hand + banana | one hand-hook | 33 x 27 x 70 | `monkey_banana_S/L` |
| Monkey, upside down by its tail | tail hook | 26 x 22 x 66 | `monkey_tail_S/L` |
| Bird, flying | hook on its back, hangs under the branch | 51 x 41 x 34 | `bird_flying_S/L` |
| Bird, round (robin) | snap clip under its feet | 18 x 36 x 34 | `bird_robin_clip6/9/12` |
| Bird, tail up (wren) | snap clip under its feet | 18 x 29 x 34 | `bird_wren_clip6/9/12` |
| Hen | flat bottom | 25 x 38 x 32 | `hen` |
| Chicks: standing, pecking, looking up, head turned | flat bottom | 14 x 16-21 x 12-20 | `chick_*` |

Each figure is about 2 to 12 g of PLA.

### Which size for your branches

- Hooks (monkeys, flying bird) just drape over the branch, so bigger is fine:
  `_S` fits branches up to 8 mm thick, `_L` up to 14 mm.
- Clips (perched birds) snap on and grip, so match the number to the branch:
  `clip9` is for a 9 mm branch and holds about 7.5 to 9.5 mm. Measure the
  branch where the bird will sit (calipers, or a ruler across it).
- Print hook and clip pieces at 100% scale. Scaling the figure scales the
  hook too, and then it no longer fits the branch.

## Printing (Bambu P1S)

- PLA or PETG, 0.2 mm layers, 3 walls, 15% infill.
- Monkeys and birds: print standing up as exported, with tree supports
  (Support: on, type "tree (auto)"). Hooks and wings need them.
  PETG is better for the snap clips; PLA clips work but can crack if forced
  onto a branch that is too thick.
- Chickens: as exported, no supports, flat on the plate. The chicks are small
  enough to print all five on one plate in under an hour.
- Colours: the banana is part of the monkey; paint it, or use the P1S AMS
  "paint" tool in Bambu Studio.

## Changing them

```
python3 critters.py              # every piece: STL to print/plant-critters, preview PNGs here
python3 critters.py monkey_tail  # only pieces whose name contains the text
python3 scene.py                 # group previews
```

Branch sizes, clip thickness and gap are at the top of `critters.py`
(`HOOK_SIZES`, `CLIP_SIZES`, `CLIP_T`, `CLIP_GAP_DEG`). Needs
`numpy scikit-image trimesh fast-simplification pillow`.

Not printed yet; the clip grip (`CLIP_T`, `CLIP_GAP_DEG`) is the part most
likely to need a tweak after the first print.
