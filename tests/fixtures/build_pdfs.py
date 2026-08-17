from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.cidfonts import UnicodeCIDFont
from reportlab.pdfgen import canvas


@dataclass(frozen=True)
class FixturePDFs:
    english: Path
    mono: Path
    dual: Path
    omitted: Path


def _write_pages(path: Path, pages: list[list[tuple[float, float, str, str]]], size=(595.28, 841.89)) -> None:
    pdf = canvas.Canvas(str(path), pagesize=size, pageCompression=0)
    for page in pages:
        for x, y, text, font in page:
            pdf.setFont(font, 11)
            pdf.drawString(x, y, text)
        pdf.showPage()
    pdf.save()


def build_pdf_fixture_set(directory: Path) -> FixturePDFs:
    directory.mkdir(parents=True, exist_ok=True)
    try:
        pdfmetrics.getFont("STSong-Light")
    except KeyError:
        pdfmetrics.registerFont(UnicodeCIDFont("STSong-Light"))

    english = directory / "english.pdf"
    _write_pages(
        english,
        [
            [(72, 770, "Introduction to TASER 2026", "Helvetica"), (72, 730, "The system uses three table agents.", "Helvetica")],
            [(72, 770, "Methods DOI 10.1000/example", "Helvetica"), (72, 730, "Table 1 reports an accuracy of 92.5 percent.", "Helvetica")],
            [(72, 770, "References", "Helvetica"), (72, 730, "Smith et al. 2024", "Helvetica")],
        ],
    )

    mono = directory / "mono.pdf"
    _write_pages(
        mono,
        [
            [(72, 770, "TASER 2026 简介", "STSong-Light"), (72, 730, "该系统使用三个表格智能体。", "STSong-Light")],
            [(72, 770, "方法 DOI 10.1000/example", "STSong-Light"), (72, 730, "表 1 报告准确率为 92.5%。", "STSong-Light")],
            [(72, 770, "References", "Helvetica"), (72, 730, "Smith et al. 2024", "Helvetica")],
        ],
    )

    dual = directory / "dual.pdf"
    _write_pages(
        dual,
        [
            [
                (48, 770, "TASER 2026 简介", "STSong-Light"),
                (48, 730, "该系统使用三个表格智能体。", "STSong-Light"),
                (650, 770, "Introduction to TASER 2026", "Helvetica"),
                (650, 730, "The system uses three table agents.", "Helvetica"),
            ],
            [
                (48, 770, "方法 DOI 10.1000/example", "STSong-Light"),
                (48, 730, "表 1 报告准确率为 92.5%。", "STSong-Light"),
                (650, 770, "Methods DOI 10.1000/example", "Helvetica"),
                (650, 730, "Table 1 reports an accuracy of 92.5 percent.", "Helvetica"),
            ],
            [
                (48, 770, "参考文献", "STSong-Light"),
                (48, 730, "Smith et al. 2024", "Helvetica"),
                (650, 770, "References", "Helvetica"),
                (650, 730, "Smith et al. 2024", "Helvetica"),
            ],
        ],
        size=(1190.56, 841.89),
    )

    omitted = directory / "omitted.pdf"
    _write_pages(
        omitted,
        [
            [(72, 770, "Introduction to TASER 2026", "Helvetica")],
            [(72, 770, "References", "Helvetica"), (72, 730, "Smith et al. 2024", "Helvetica")],
        ],
    )
    return FixturePDFs(english=english, mono=mono, dual=dual, omitted=omitted)
