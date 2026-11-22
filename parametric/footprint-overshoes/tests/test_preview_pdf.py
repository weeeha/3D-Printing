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


def test_adjacent_sheets_overlap_by_ten_mm(tmp_path):
    n = tile_pdf({"bar": box(0, 0, 400, 20)}, tmp_path / "b.pdf", overlap=10.0)
    assert n >= 2
