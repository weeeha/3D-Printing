#!/usr/bin/env python3
"""Build the footprint-overshoes parts, renders, the 1:1 paper template and report.json.

    .venv/bin/python build.py --set first-test --side right --out out/
    .venv/bin/python build.py --outline inputs/other.json --out out/        (replaces the default Chelsea)
    .venv/bin/python build.py --placeholder --out out/                      (adds the 305 x 112 stand-in)
    .venv/bin/python build.py --export-3mf ...                              (refused while a placeholder is an input)
"""
from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path

import cadquery as cq
import numpy as np
import trimesh
from shapely.geometry import Point
from shapely import affinity
from shapely.ops import unary_union

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from overshoe._paths import add_cad_skill  # noqa: E402

add_cad_skill()

from overshoe.base import bolt_lengths, build_base, build_toe_spacer, rocker_in_pocket  # noqa: E402
from overshoe.bolts import bolt_pattern  # noqa: E402
from overshoe.outline import (PLACEHOLDERS, bed_fit, load_outline, load_rocker, mirror,  # noqa: E402
                              placeholder_outline, pocket_outline)
from overshoe.params import P  # noqa: E402
from overshoe.preview_pdf import tile_pdf  # noqa: E402
from overshoe.rules import rule_report  # noqa: E402
from overshoe.shapes.reversed import reversed_stamp  # noqa: E402
from overshoe.stamp import build_stamp  # noqa: E402
from overshoe.straps import build_coupon, build_keeper, build_peg, build_strap  # noqa: E402

DEFAULT_OUTLINES = [HERE / "inputs" / "vessi-chelsea-10.json"]
PRINT_DIR = HERE.parent.parent / "print" / "footprint-overshoes"   # default: <PRINT_DIR>/<set>/

# grams_est: TPU 95A is 1.21 g/cm3. The print is 4 walls of 0.42 mm lines over the whole surface
# (the shell), plus 5 solid layers of 0.2 mm under the top and over the bottom, plus 25% gyroid in
# whatever volume is left. shell + top/bottom is capped at the part's volume.
DENSITY = 1.21e-3        # g per mm3
LINE_W = 0.42            # mm
WALLS = 4
LAYER_H = 0.2            # mm
SOLID_LAYERS = 5         # top and bottom each
INFILL = 0.25


def grams_est(mesh: trimesh.Trimesh) -> float:
    vol = abs(float(mesh.volume))
    shell = WALLS * LINE_W * float(mesh.area)
    projected = float(np.sum(np.abs(mesh.face_normals[:, 2]) * mesh.area_faces)) / 2    # XY footprint, top face counted once
    top_bottom = 2 * SOLID_LAYERS * LAYER_H * projected
    solid = min(shell + top_bottom, vol)
    return (solid + INFILL * (vol - solid)) * DENSITY


def to_mesh(wp: cq.Workplane) -> trimesh.Trimesh:
    with tempfile.TemporaryDirectory() as d:
        path = Path(d) / "p.stl"
        cq.exporters.export(wp, str(path), tolerance=0.1, angularTolerance=0.2)
        return trimesh.load(str(path), force="mesh")


def printer_for(mesh: trimesh.Trimesh) -> tuple[str, float]:
    """P1S when the part's XY footprint fits 256 mm with the bed margin, else the Chiron, else 'none'."""
    from shapely.geometry import MultiPoint
    footprint = MultiPoint(mesh.vertices[:, :2]).convex_hull
    for name, bed in (("P1S", P.p1s_bed), ("Chiron", P.chiron_bed)):
        fits, angle = bed_fit(footprint, bed)
        if fits:
            return name, round(float(angle), 1)
    return "none", round(float(bed_fit(footprint, P.chiron_bed)[1]), 1)


def render_png(mesh: trimesh.Trimesh, png: Path, title: str) -> None:
    """Isometric render with a title and a bounding-box line. cad-skill's render_single adds a
    "PLA estimate" footer, which is wrong for TPU, so the frame is drawn here without it."""
    from PIL import Image, ImageDraw
    from preview import _get_font, render_view
    img = render_view(mesh, elev=25, azim=-60, width=1000, height=700)
    canvas = Image.new("RGB", (img.width, img.height + 70), "white")
    canvas.paste(img, (0, 40))
    draw = ImageDraw.Draw(canvas)
    e = mesh.bounding_box.extents
    draw.text((canvas.width // 2, 10), title, fill="black", font=_get_font(20), anchor="mt")
    draw.text((canvas.width // 2, canvas.height - 12), f"{e[0]:.1f} x {e[1]:.1f} x {e[2]:.1f} mm",
              fill="gray", font=_get_font(13), anchor="mb")
    canvas.save(str(png))


def render_underside(mesh: trimesh.Trimesh, png: Path) -> None:
    """The ground-contact face: the mesh is turned over (render only, the STL is untouched) and seen from above."""
    from preview import render_view
    flipped = mesh.copy()
    flipped.apply_transform(trimesh.transformations.rotation_matrix(np.pi, [1, 0, 0]))
    flipped.apply_translation([0, 0, -flipped.bounds[0][2]])
    render_view(flipped, 35, 300, 1000, 700).save(str(png))


def part_record(mesh: trimesh.Trimesh, rules: list[str], qty: int, qty_per: str) -> dict:
    printer, angle = printer_for(mesh)
    return {"bbox": [round(float(v), 1) for v in mesh.extents], "qty": qty, "qty_per": qty_per,
            "grams_est": round(grams_est(mesh), 1), "printer": printer, "bed_angle": angle, "rules": rules}


# prints needed: (per foot, or total for the whole job)
QTY = {"base": (1, "foot"), "stamp": (1, "foot"), "strap": (1, "foot"), "toe_spacer": (1, "foot"),
       "peg": (2, "foot"), "keeper": (2, "foot"), "coupon": (1, "total"), "assembly": (0, "not printed")}


def qty_for(name: str) -> tuple[int, str]:
    key = "toe_spacer" if name.startswith("toe_spacer") else name.split("_")[0]
    return QTY[key]


def courtside_label(paths: list[Path], placeholder: bool) -> str:
    """Where the second shoe's outline came from: the second real outline's file name, the stand-in, or nothing."""
    if len(paths) > 1:
        return paths[1].name
    return "placeholder stand-in" if placeholder else "not scanned"


def parse(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--set", dest="part_set", choices=["first-test", "all"], default="first-test")
    ap.add_argument("--side", choices=["right", "left", "both"], default="right")
    ap.add_argument("--out", type=Path, default=HERE / "out")
    ap.add_argument("--outline", type=Path, action="append", help="sole outline JSON (repeatable); replaces the default Chelsea")
    ap.add_argument("--placeholder", action="store_true", help="add the 305 x 112 stand-in (for the unscanned Courtside)")
    ap.add_argument("--print-dir", type=Path, default=None, help="where --export-3mf writes (default print/footprint-overshoes/<set>/)")
    ap.add_argument("--export-3mf", action="store_true", help="write print-ready .3mf files; refused while a placeholder is an input")
    return ap.parse_args(argv)


def main(argv=None) -> int:
    args = parse(argv)
    if args.part_set == "all":
        print("--set all: only first-test is available until the animal stamps exist (Task 11)", file=sys.stderr)
        return 2
    paths = [p.resolve() for p in args.outline] if args.outline else DEFAULT_OUTLINES
    shoes = [load_outline(p) for p in paths]
    chelsea, rocker_raw = shoes[0], load_rocker(paths[0])
    if args.placeholder:
        shoes.append(placeholder_outline())
    placeholder_in = any(s in PLACEHOLDERS for s in shoes)
    if args.export_3mf and placeholder_in:
        print("refusing --export-3mf: a placeholder outline is an input, so the pocket is not the real shoe's", file=sys.stderr)
        return 2

    out = args.out
    out.mkdir(parents=True, exist_ok=True)
    pocket = pocket_outline(shoes)
    rocker = rocker_in_pocket(rocker_raw, chelsea, pocket) if rocker_raw else None
    sides = ["right", "left"] if args.side == "both" else [args.side]

    courtside = courtside_label(paths, args.placeholder)
    shoe_names = [p.stem for p in paths] + (["placeholder"] if args.placeholder else [])
    report: dict = {"outline_sources": [str(p.relative_to(HERE)) if p.is_relative_to(HERE) else str(p) for p in paths]
                    + (["placeholder 305 x 112"] if args.placeholder else []),
                    "placeholder": placeholder_in, "courtside": courtside,
                    "toe_spacers": [], "bolts": {}}
    stamp_shape_right = None
    exports: list[tuple[str, cq.Workplane]] = []

    def emit(name: str, wp: cq.Workplane | None, rules: list[str] | None = None, mesh: trimesh.Trimesh | None = None):
        mesh = mesh if mesh is not None else to_mesh(wp)
        mesh.export(str(out / f"{name}.stl"))
        render_png(mesh, out / f"{name}.png", name.replace("_", " "))
        report[name] = part_record(mesh, rules or [], *qty_for(name))
        if wp is not None:
            exports.append((name, wp))
        print(f"  {name}: {report[name]['bbox']} mm, ~{report[name]['grams_est']} g, {report[name]['printer']}", flush=True)
        return mesh

    print(f"building {args.part_set} for {', '.join(sides)} from {report['outline_sources']}", flush=True)
    for side in sides:
        frame = mirror(pocket) if side == "left" else pocket
        base = build_base(pocket, side, rocker)
        report["bolts"][side] = bolt_lengths(pocket, rocker)
        # a toe spacer is a separate printed plug in the base's frame, one for every shoe shorter than the pocket
        for shoe, shoe_name in zip(shoes, shoe_names):
            spacer = build_toe_spacer(frame, mirror(shoe) if side == "left" else shoe, rocker)
            if spacer is not None:
                emit(f"toe_spacer_{shoe_name}_{side}", spacer)
                report["toe_spacers"].append(f"toe_spacer_{shoe_name}_{side}")
        shape = reversed_stamp(chelsea, side, pocket=frame)
        if side == "right":
            stamp_shape_right = shape
        stamp = build_stamp(shape, pocket, rocker)
        rules = rule_report(shape, frame.buffer(P.wall))
        bm = emit(f"base_{side}", base)
        sm = emit(f"stamp_reversed_{side}", stamp, rules)
        render_underside(sm, out / f"stamp_reversed_{side}_tread.png")
        both = trimesh.util.concatenate([bm, sm])
        emit(f"assembly_{side}", None, mesh=both)
        report[f"assembly_{side}"]["grams_est"] = round(report[f"base_{side}"]["grams_est"] + report[f"stamp_reversed_{side}"]["grams_est"], 1)
        emit(f"strap_instep_{side}", build_strap("instep"))
        emit(f"strap_heel_{side}", build_strap("heel"))
    emit("peg", build_peg())            # side-independent; two are needed per foot, one is exported
    emit("keeper", build_keeper())
    emit("coupon", build_coupon())

    # bolts for a pair of feet: the other foot has the same lengths (the floor is the same across Y)
    per_foot = report["bolts"].get("right") or report["bolts"].get("left")
    report["bolt_shopping_pair"] = {f"M5x{L:g}": 2 * per_foot.count(L) for L in sorted(set(per_foot))}
    report["nuts_pair"] = 2 * len(per_foot)

    # 1:1 template: Chelsea sole (heel aligned the way the pocket places it), base outline, stamp's ground face, bolts
    shoe_in_pocket = affinity.translate(chelsea, pocket.bounds[0] + P.clearance - chelsea.bounds[0], 0)
    ref = stamp_shape_right if stamp_shape_right is not None else reversed_stamp(chelsea, "right", pocket=pocket)
    contact = ref.relief.buffer(0).difference(ref.grooves.buffer(0))
    holes = [Point(x, y).buffer(P.bolt / 2 + 0.25, 32) for x, y in bolt_pattern(pocket)]
    layers = {"Chelsea sole": shoe_in_pocket, "base outline": pocket.buffer(P.wall, join_style=1),
              "stamp ground face": contact, "bolt holes": unary_union(holes)}
    pages = tile_pdf(layers, out / "outlines-1to1.pdf", placeholder=placeholder_in, foot="RIGHT foot")
    report["pdf"] = {"file": "outlines-1to1.pdf", "pages": pages}
    print(f"  outlines-1to1.pdf: {pages} sheets", flush=True)

    if args.export_3mf:
        pdir = args.print_dir or PRINT_DIR / args.part_set
        pdir.mkdir(parents=True, exist_ok=True)
        for name, wp in exports:
            cq.exporters.export(wp, str(pdir / f"{name}.3mf"))
        print(f"  3mf files in {pdir}")

    (out / "report.json").write_text(json.dumps(report, indent=2) + "\n")
    unfit = [k for k, v in report.items() if isinstance(v, dict) and v.get("printer") == "none"]
    if unfit:
        print(f"WARNING: fits neither the P1S nor the Chiron bed: {', '.join(unfit)}", file=sys.stderr)
        return 1
    print(f"wrote {out / 'report.json'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
