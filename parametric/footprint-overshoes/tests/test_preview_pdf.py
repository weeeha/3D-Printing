import re

import pypdf
import pytest
from shapely.geometry import box

from overshoe.preview_pdf import tile_pdf


def test_pdf_scale(tmp_path):
    tile_pdf({"square": box(0, 0, 100, 100)}, tmp_path / "t.pdf")
    page = pypdf.PdfReader(tmp_path / "t.pdf").pages[0]
    assert float(page.mediabox.width) == pytest.approx(612)            # US Letter
    rects = re.findall(rb"[\d.]+ [\d.]+ ([\d.]+) ([\d.]+) re", page.get_contents().get_data())
    assert any(abs(float(w) - 283.46) < 0.1 and abs(float(h) - 283.46) < 0.1 for w, h in rects)  # 100 mm check square


def test_pdf_tiles_a_raptor(tmp_path):
    assert tile_pdf({"raptor": box(0, 0, 390, 300)}, tmp_path / "r.pdf") >= 4


def test_pdf_page_count_matches_file(tmp_path):
    n = tile_pdf({"raptor": box(0, 0, 390, 300)}, tmp_path / "r.pdf")
    assert len(pypdf.PdfReader(tmp_path / "r.pdf").pages) == n


def test_every_sheet_carries_label_check_square_and_cut_marks(tmp_path):
    tile_pdf({"raptor": box(0, 0, 390, 300)}, tmp_path / "r.pdf")
    reader = pypdf.PdfReader(tmp_path / "r.pdf")
    for page in reader.pages:
        text = page.extract_text()
        assert "print at 100% / actual size" in text
        assert re.search(r"row \d+ of \d+", text) and re.search(r"column \d+ of \d+", text)
        data = page.get_contents().get_data()
        assert re.search(rb"[\d.]+ [\d.]+ 283\.\d+ 283\.\d+ re", data)   # check square
        assert data.count(b" l\n") >= 8 or data.count(b" l ") >= 8        # cut marks (two strokes per corner)


def test_placeholder_is_written_large(tmp_path):
    tile_pdf({"s": box(0, 0, 100, 100)}, tmp_path / "p.pdf", placeholder=True)
    assert "PLACEHOLDER" in pypdf.PdfReader(tmp_path / "p.pdf").pages[0].extract_text()
    tile_pdf({"s": box(0, 0, 100, 100)}, tmp_path / "q.pdf")
    assert "PLACEHOLDER" not in pypdf.PdfReader(tmp_path / "q.pdf").pages[0].extract_text()


def test_placeholder_detected_from_the_registry(tmp_path):
    from overshoe.outline import placeholder_outline
    tile_pdf({"shoe": placeholder_outline()}, tmp_path / "p.pdf")
    assert "PLACEHOLDER" in pypdf.PdfReader(tmp_path / "p.pdf").pages[0].extract_text()


def _paths(page):
    """Closed outline paths of a sheet, as lists of (x, y) in pt, in drawing order."""
    data = page.get_contents().get_data().decode("latin1")
    out = []
    for line in data.splitlines():
        if line.endswith("l h") or " l h" in line:
            out.append([(float(x), float(y)) for x, y in re.findall(r"([\d.]+) ([\d.]+) [ml]\b", line)])
    return out


def test_feature_straddling_a_seam_appears_on_both_sheets(tmp_path):
    from overshoe import preview_pdf as pp
    w = 11 * 25.4 - 2 * pp.MARGIN                          # landscape printable width: the layout needs fewest sheets
    seam = w - pp.PAD                                      # world x where sheet 1 ends (drawing starts 5 mm left of x=0)
    n = tile_pdf({"bar": box(0, 0, 400, 5), "mark": box(seam - 4, 0, seam + 4, 5)}, tmp_path / "b.pdf")
    assert n == 2
    first, second = pypdf.PdfReader(tmp_path / "b.pdf").pages
    left, right = pp.MARGIN * pp.MM, (pp.MARGIN + w) * pp.MM
    mark1 = [x for x, _ in _paths(first)[1]]
    mark2 = [x for x, _ in _paths(second)[1]]
    assert min(mark1) < right < max(mark1)                 # cut by the right edge of sheet 1
    assert left < min(mark2) and max(mark2) < right        # whole, inside sheet 2: the 10 mm overlap carries it
    assert min(mark2) - left == pytest.approx((10 - 4) * pp.MM, abs=1.0)   # 6 mm in from the left edge


def test_labels_stay_8mm_from_every_edge(tmp_path):
    tile_pdf({"raptor": box(0, 0, 390, 300)}, tmp_path / "r.pdf")
    page = pypdf.PdfReader(tmp_path / "r.pdf").pages[0]
    boxes = []
    def visit(text, cm, tm, font, size):
        if text.strip():
            boxes.append((tm[4], tm[5], len(text) * size * 0.5))
    page.extract_text(visitor_text=visit)
    edge = 8 * 72 / 25.4
    W, H = float(page.mediabox.width), float(page.mediabox.height)
    texts = [b for b in boxes if b[2] < 600]
    assert texts
    for x, y, _ in texts:
        assert edge <= x and edge <= y <= H - edge and x <= W - edge


def test_one_hundred_mm_outline_measures_283_pt(tmp_path):
    """The 1:1 claim: a 100 mm outline drawn through the real outline path spans 283.46 pt."""
    tile_pdf({"ruler": box(10, 10, 110, 40)}, tmp_path / "m.pdf")
    xs = [x for x, _ in _paths(pypdf.PdfReader(tmp_path / "m.pdf").pages[0])[0]]
    assert max(xs) - min(xs) == pytest.approx(283.46, abs=0.5)


from tests.helpers import pdf_sheets, square_touches_paths  # noqa: E402


def test_check_square_sits_in_free_space_on_every_sheet(tmp_path):
    # the top-left corner of sheet 1 is drawn on, so the square must move to a free corner
    n = tile_pdf({"raptor": box(0, 0, 390, 300), "inner": box(30, 30, 120, 120)}, tmp_path / "r.pdf")
    sheets = pdf_sheets(tmp_path / "r.pdf")
    assert len(sheets) == n >= 4
    for k, s in enumerate(sheets):
        assert not square_touches_paths(s), f"sheet {k + 1}: check square touches a drawn path"
        assert not s["dashed"]
        assert s["area"].buffer(0.01).contains(s["square"])


def test_check_square_goes_dashed_and_light_when_no_corner_is_free(tmp_path):
    from overshoe.preview_pdf import CHECK, place_check_square
    from shapely.geometry import LineString
    rings = [LineString([(x, -50), (x, 250)]) for x in range(0, 200, 20)]    # hatching under every corner
    left, bottom, free = place_check_square(rings, 0, 0, 180, 180)
    assert free is False and (left, bottom) in {(0, 80), (80, 80), (0, 0), (80, 0)}
    tile_pdf({"hatch": box(0, 0, 3, 3), "h2": box(3, 0, 6, 3)}, tmp_path / "ok.pdf")
    assert pdf_sheets(tmp_path / "ok.pdf")[0]["dashed"] is False
    from overshoe import preview_pdf as pp
    hatch = {f"s{i}": box(i * 18, 0, i * 18 + 3, 400) for i in range(10)}    # a comb across two sheets
    tile_pdf(hatch, tmp_path / "bad.pdf")
    assert any(s["dashed"] for s in pdf_sheets(tmp_path / "bad.pdf"))


def test_label_names_the_foot(tmp_path):
    tile_pdf({"a": box(0, 0, 390, 300)}, tmp_path / "f.pdf", foot="RIGHT foot")
    for s in pdf_sheets(tmp_path / "f.pdf"):
        assert "RIGHT foot" in s["text"]


def test_each_layer_colour_draws_a_path(tmp_path):
    from overshoe.preview_pdf import COLOURS
    layers = {n: box(10 * i, 10 * i, 10 * i + 50, 10 * i + 50) for i, n in enumerate("abcd")}
    tile_pdf(layers, tmp_path / "c.pdf")
    drawn = pdf_sheets(tmp_path / "c.pdf")[0]["paths"]
    for col in COLOURS[:4]:
        assert any(abs(c[0] - col[0]) < 0.011 and abs(c[1] - col[1]) < 0.011 and abs(c[2] - col[2]) < 0.011 and v
                   for c, v in drawn.items()), col
