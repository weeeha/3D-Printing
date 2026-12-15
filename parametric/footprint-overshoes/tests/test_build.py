import pytest

pytest.skip("rewritten in Task 5", allow_module_level=True)

"""Build tests: one real first-test build per module (it takes a minute or more)."""
import json
import subprocess
import sys
from pathlib import Path

import pypdf
import pytest
import trimesh

from tests.helpers import pdf_sheets, square_touches_paths

HERE = Path(__file__).resolve().parent.parent
BUILD = HERE / "build.py"
RIGHT_PARTS = ["base_right", "stamp_reversed_right", "assembly_right", "strap_instep_right",
               "strap_heel_right", "peg", "keeper", "coupon"]


def run_build(*args, out):
    return subprocess.run([sys.executable, str(BUILD), *args, "--out", str(out)],
                          capture_output=True, text=True, cwd=HERE)


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    out = tmp_path_factory.mktemp("first_test")
    r = run_build("--set", "first-test", "--side", "right", "--export-3mf", "--print-dir", str(out / "3mf"), out=out)   # 3mf stays in tmp, never the repo
    assert r.returncode == 0, r.stdout + r.stderr
    return out


@pytest.fixture(scope="module")
def built_both(tmp_path_factory):
    """Both feet on the real Chelsea alone, no placeholder: the case the symmetric placeholder hid."""
    out = tmp_path_factory.mktemp("both")
    r = run_build("--set", "first-test", "--side", "both", out=out)
    assert r.returncode == 0, r.stdout + r.stderr
    return out


@pytest.fixture(scope="module")
def built_placeholder(tmp_path_factory):
    out = tmp_path_factory.mktemp("placeholder")
    r = run_build("--set", "first-test", "--side", "both", "--placeholder", out=out)
    assert r.returncode == 0, r.stdout + r.stderr
    return out


def test_build_first_test_writes_parts(built):
    for name in RIGHT_PARTS:
        assert (built / f"{name}.stl").stat().st_size > 1000, name
        assert (built / f"{name}.png").stat().st_size > 1000, name
    assert (built / "outlines-1to1.pdf").exists()
    assert (built / "report.json").exists()


def test_stamp_hangs_under_the_base(built):
    base = trimesh.load(str(built / "base_right.stl"), force="mesh")
    stamp = trimesh.load(str(built / "stamp_reversed_right.stl"), force="mesh")
    both = trimesh.load(str(built / "assembly_right.stl"), force="mesh")
    assert base.bounds[0][2] == pytest.approx(0, abs=0.01)
    assert stamp.bounds[1][2] == pytest.approx(0, abs=0.01) and stamp.bounds[0][2] == pytest.approx(-25, abs=0.01)
    assert both.bounds[0][2] == pytest.approx(-25, abs=0.01) and both.bounds[1][2] == pytest.approx(base.bounds[1][2], abs=0.01)


def test_report_shape(built):
    r = json.loads((built / "report.json").read_text())
    assert r["courtside"] == "not scanned"
    assert r["toe_spacers"] == []
    assert r["bolts"]["right"] == [20.0] * 4 and set(r["bolts"]) == {"right"}     # floor 9.3 mm at the heel, 12.5 at the ball
    assert r["bolt_shopping_pair"] == {"M5x20": 8} and r["nuts_pair"] == 8
    assert r["pdf"]["pages"] >= 2 and r["pdf"]["file"] == "outlines-1to1.pdf"
    assert "outlines-1to1.pdf" not in r
    assert r["placeholder"] is False
    assert r["outline_sources"] and "vessi-chelsea-10" in r["outline_sources"][0]
    for name in RIGHT_PARTS:
        part = r[name]
        assert set(part) >= {"bbox", "grams_est", "printer", "bed_angle", "rules", "qty", "qty_per"}
        assert part["grams_est"] > 0
        assert part["printer"] in ("P1S", "Chiron")
    assert r["stamp_reversed_right"]["rules"] == []
    assert r["peg"]["printer"] == "P1S" and r["coupon"]["printer"] == "P1S"
    qty = {n: (r[n]["qty"], r[n]["qty_per"]) for n in RIGHT_PARTS}
    assert qty == {"base_right": (1, "foot"), "stamp_reversed_right": (1, "foot"), "assembly_right": (0, "not printed"),
                   "strap_instep_right": (1, "foot"), "strap_heel_right": (1, "foot"), "peg": (2, "foot"),
                   "keeper": (2, "foot"), "coupon": (1, "total")}


def test_first_test_weight_under_700g(built):
    r = json.loads((built / "report.json").read_text())
    assert r["base_right"]["grams_est"] + r["stamp_reversed_right"]["grams_est"] < 700


def test_pdf_has_the_four_layers_and_labels(built):
    from overshoe.preview_pdf import COLOURS
    sheets = pdf_sheets(built / "outlines-1to1.pdf")
    assert len(sheets) >= 2
    text = sheets[0]["text"]
    assert "print at 100% / actual size" in text
    assert "PLACEHOLDER" not in text
    for s in sheets:
        assert "RIGHT foot" in s["text"]
    for col in COLOURS[:4]:       # sole, base outline, stamp ground face, bolt holes: each draws a path somewhere
        n = sum(len(v) for c, v in (item for s in sheets for item in s["paths"].items())
                if all(abs(a - b) < 0.011 for a, b in zip(c, col)))
        assert n >= 1, f"layer colour {col} draws nothing"


def test_check_square_is_clear_of_every_outline(built):
    sheets = pdf_sheets(built / "outlines-1to1.pdf")
    for k, s in enumerate(sheets):
        assert not square_touches_paths(s), f"sheet {k + 1}: the check square overlaps an outline"
        assert not s["dashed"], f"sheet {k + 1} had no free corner"


def test_export_3mf_writes_loadable_files(built):
    for name in RIGHT_PARTS:
        if name == "assembly_right":
            continue                       # the assembly is for looking at, not printing
        f = built / "3mf" / f"{name}.3mf"
        assert f.stat().st_size > 500, name
        mesh = trimesh.load(str(f), force="mesh")
        assert len(mesh.faces) > 10 and mesh.volume > 0, name
    assert not (HERE.parent.parent / "print" / "footprint-overshoes" / "first-test").exists()


def test_placeholder_build(built_placeholder):
    out = built_placeholder
    r = json.loads((out / "report.json").read_text())
    assert r["placeholder"] is True
    assert r["courtside"] == "placeholder stand-in"
    # the Chelsea is shorter than the 305 mm stand-in, so it gets a spacer on each side
    assert r["toe_spacers"] == ["toe_spacer_vessi-chelsea-10_right", "toe_spacer_vessi-chelsea-10_left"]
    for name in r["toe_spacers"]:
        assert (out / f"{name}.stl").stat().st_size > 500 and name in r
        assert r[name]["qty"] == 1 and r[name]["qty_per"] == "foot"
    assert not list(out.glob("toe_spacer_placeholder*"))        # the longest shoe needs none
    assert "PLACEHOLDER" in pypdf.PdfReader(out / "outlines-1to1.pdf").pages[0].extract_text()


def test_left_side_mirrors_right(built_placeholder, built_both):
    # placeholder build: both sides mirror each other
    out = built_placeholder
    for name in ("base_left", "stamp_reversed_left"):
        assert (out / f"{name}.stl").stat().st_size > 1000, name
    right = trimesh.load(str(out / "base_right.stl"), force="mesh")
    left = trimesh.load(str(out / "base_left.stl"), force="mesh")
    assert left.bounds[0][1] == pytest.approx(-right.bounds[1][1], abs=0.5)
    assert left.bounds[1][1] == pytest.approx(-right.bounds[0][1], abs=0.5)
    assert left.extents[0] == pytest.approx(right.extents[0], abs=0.5)
    # real Chelsea alone, no placeholder: --side both succeeded (built_both asserts it) and the left base and stamp mirror too
    out = built_both
    r = json.loads((out / "report.json").read_text())
    assert r["placeholder"] is False and r["toe_spacers"] == []
    assert set(r["bolts"]) == {"right", "left"} and r["bolts"]["left"] == r["bolts"]["right"]
    assert r["bolt_shopping_pair"] == {"M5x20": 8}
    for part in ("base", "stamp_reversed"):
        a = trimesh.load(str(out / f"{part}_right.stl"), force="mesh")
        b = trimesh.load(str(out / f"{part}_left.stl"), force="mesh")
        assert b.bounds[0][1] == pytest.approx(-a.bounds[1][1], abs=0.5) and b.bounds[1][1] == pytest.approx(-a.bounds[0][1], abs=0.5)
        assert b.is_watertight and b.volume == pytest.approx(a.volume, rel=0.03)


def test_courtside_label():
    import build
    chelsea, other = Path("inputs/vessi-chelsea-10.json"), Path("inputs/vessi-courtside-10.json")
    assert build.courtside_label([chelsea], False) == "not scanned"
    assert build.courtside_label([chelsea], True) == "placeholder stand-in"
    assert build.courtside_label([chelsea, other], False) == "vessi-courtside-10.json"
    assert build.courtside_label([chelsea, other], True) == "vessi-courtside-10.json"


def test_renders_carry_no_pla_footer(monkeypatch, tmp_path):
    import build
    import preview
    monkeypatch.setattr(preview, "_info_lines", lambda tm: pytest.fail("cad-skill's PLA footer was used"))
    png = tmp_path / "box.png"
    build.render_png(trimesh.creation.box(extents=(20, 20, 10)), png, "box")
    assert png.stat().st_size > 1000


def test_set_all_is_refused(tmp_path):
    r = run_build("--set", "all", out=tmp_path)
    assert r.returncode != 0
    assert "only first-test is available until the animal stamps exist (Task 11)" in r.stderr


def test_export_refuses_placeholder(tmp_path):
    r = run_build("--set", "first-test", "--side", "right", "--placeholder", "--export-3mf", out=tmp_path)
    assert r.returncode != 0
    assert "placeholder" in (r.stdout + r.stderr).lower()
    assert not list(tmp_path.glob("*.3mf"))


def test_grams_estimate_formula():
    import build
    cube = trimesh.creation.box(extents=(100, 100, 100))
    g = build.grams_est(cube)
    vol = 1_000_000.0
    shell = 4 * build.LINE_W * 6 * 100 * 100                 # four walls over the whole surface
    tb = 2 * build.SOLID_LAYERS * build.LAYER_H * 100 * 100  # solid top and bottom
    solid = shell + tb
    expected = (solid + 0.25 * (vol - solid)) * 1.21e-3
    assert g == pytest.approx(expected, rel=1e-6)
    assert g < vol * 1.21e-3


def test_printer_none_when_a_part_fits_no_bed():
    import build
    assert build.printer_for(trimesh.creation.box(extents=(500, 500, 10)))[0] == "none"
    assert build.printer_for(trimesh.creation.box(extents=(300, 300, 10)))[0] == "Chiron"
    assert build.printer_for(trimesh.creation.box(extents=(100, 100, 10)))[0] == "P1S"
