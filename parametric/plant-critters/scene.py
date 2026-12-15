"""Group previews: everything on one branch, and the chicken family."""
import os

import numpy as np
import trimesh

import render
from critters import COL, OUT, HERE, branch_mesh


def load(name, dx=0, dy=0, rz=0):
    m = trimesh.load(os.path.join(OUT, name + '.stl'))
    if rz:
        m.apply_transform(trimesh.transformations.rotation_matrix(np.radians(rz), [0, 0, 1]))
    m.apply_translation([dx, dy, 0])
    return m


def sheet(items, path, az=-25, el=12, px=0.15):
    render.render(items, render.view(az, el), px=px).save(path)


branch = [('monkey_hang_S', -78, COL['monkey']), ('bird_robin_clip9', -50, COL['bird2']),
          ('monkey_banana_S', -22, COL['monkey']), ('bird_wren_clip9', 8, (150, 116, 80)),
          ('monkey_tail_S', 34, COL['monkey']), ('bird_flying_S', 70, COL['bird'])]
items = [(load(n, x), c) for n, x, c in branch]
items.append((branch_mesh(8.0, -100, 100), COL['branch']))
sheet(items, os.path.join(HERE, 'preview', 'all_on_branch.png'))

flock = [('hen', 0, 0, 0), ('chick_stand', -24, -14, 20), ('chick_peck', 20, -16, -30),
         ('chick_lookup', -26, 14, 40), ('chick_turn', 22, 14, -15)]
items = [(load(n, x, y, r), COL['hen'] if n == 'hen' else COL['chick']) for n, x, y, r in flock]
sheet(items, os.path.join(HERE, 'preview', 'chicken_family.png'), az=-20, el=25, px=0.07)
