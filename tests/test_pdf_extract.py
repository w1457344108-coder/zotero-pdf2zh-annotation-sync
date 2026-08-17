from pathlib import Path

import pytest

from fixtures.build_pdfs import build_pdf_fixture_set


@pytest.fixture(scope="session")
def fixture_pdfs(tmp_path_factory):
    return build_pdf_fixture_set(tmp_path_factory.mktemp("pdfs"))


def test_extracts_words_boxes_and_page_metadata(fixture_pdfs):
    from pdf2zh_sync.pdf_extract import extract_document

    document = extract_document(fixture_pdfs.english)
    assert len(document.pages) == 3
    assert document.pages[0].words[0].text == "Introduction"
    assert document.pages[0].width == pytest.approx(595.28, abs=0.1)
    assert document.pages[0].height == pytest.approx(841.89, abs=0.1)
    assert document.pages[0].rotation == 0
    assert document.sha256
    assert Path(document.path) == fixture_pdfs.english.resolve()


def test_extracts_cjk_and_dual_page_geometry(fixture_pdfs):
    from pdf2zh_sync.pdf_extract import extract_document

    mono = extract_document(fixture_pdfs.mono)
    dual = extract_document(fixture_pdfs.dual)
    assert any("智能体" in word.text for word in mono.pages[0].words)
    assert dual.pages[0].width == pytest.approx(1190.56, abs=0.1)
    assert any(word.x0 > 600 and word.text == "Introduction" for word in dual.pages[0].words)


def test_missing_or_non_pdf_is_rejected(tmp_path):
    from pdf2zh_sync.pdf_extract import PDFExtractionError, extract_document

    with pytest.raises(PDFExtractionError, match="does not exist"):
        extract_document(tmp_path / "missing.pdf")
    bad = tmp_path / "bad.pdf"
    bad.write_text("not a PDF", encoding="utf-8")
    with pytest.raises(PDFExtractionError, match="cannot read PDF"):
        extract_document(bad)
