from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path

import pdfplumber
from pypdf import PdfReader

from .geometry import Box


class PDFExtractionError(RuntimeError):
    pass


@dataclass(frozen=True)
class Word:
    text: str
    x0: float
    top: float
    x1: float
    bottom: float
    line_id: int

    @property
    def center(self) -> tuple[float, float]:
        return ((self.x0 + self.x1) / 2.0, (self.top + self.bottom) / 2.0)

    def pdf_rect(self, page_height: float) -> tuple[float, float, float, float]:
        return (self.x0, page_height - self.bottom, self.x1, page_height - self.top)


@dataclass(frozen=True)
class PageLayout:
    index: int
    width: float
    height: float
    crop_box: Box
    media_box: Box
    rotation: int
    words: tuple[Word, ...]
    text: str
    label: str = ""

    def words_on_line(self, line_id: int) -> tuple[Word, ...]:
        return tuple(word for word in self.words if word.line_id == line_id)


@dataclass(frozen=True)
class DocumentLayout:
    path: str
    sha256: str
    pages: tuple[PageLayout, ...]


def _box(raw_box) -> Box:
    return Box(float(raw_box.left), float(raw_box.bottom), float(raw_box.right), float(raw_box.top))


def _assign_lines(raw_words: list[dict[str, object]]) -> tuple[Word, ...]:
    ordered = sorted(raw_words, key=lambda item: (float(item["top"]), float(item["x0"])))
    line_tops: list[float] = []
    result: list[Word] = []
    for item in ordered:
        top = float(item["top"])
        line_id = next((index for index, known in enumerate(line_tops) if abs(known - top) <= 3.0), -1)
        if line_id < 0:
            line_id = len(line_tops)
            line_tops.append(top)
        result.append(
            Word(
                text=str(item["text"]),
                x0=float(item["x0"]),
                top=top,
                x1=float(item["x1"]),
                bottom=float(item["bottom"]),
                line_id=line_id,
            )
        )
    return tuple(sorted(result, key=lambda word: (word.line_id, word.x0)))


def extract_document(path: str | Path) -> DocumentLayout:
    pdf_path = Path(path).expanduser()
    if not pdf_path.exists():
        raise PDFExtractionError(f"PDF does not exist: {pdf_path}")
    if not pdf_path.is_file():
        raise PDFExtractionError(f"PDF path is not a file: {pdf_path}")

    resolved = pdf_path.resolve()
    try:
        digest = sha256(resolved.read_bytes()).hexdigest()
        reader = PdfReader(str(resolved), strict=False)
        if reader.is_encrypted:
            try:
                reader.decrypt("")
            except Exception as exc:  # pragma: no cover - encrypted fixtures vary by backend
                raise PDFExtractionError(f"cannot decrypt PDF: {resolved}") from exc
        with pdfplumber.open(str(resolved)) as plumber:
            if len(reader.pages) != len(plumber.pages):
                raise PDFExtractionError("PDF readers disagree about page count")
            pages: list[PageLayout] = []
            page_labels = reader.page_labels
            for index, (raw_page, parsed_page) in enumerate(zip(reader.pages, plumber.pages, strict=True)):
                raw_words = parsed_page.extract_words(
                    x_tolerance=2,
                    y_tolerance=3,
                    keep_blank_chars=False,
                    use_text_flow=False,
                )
                words = _assign_lines(raw_words)
                pages.append(
                    PageLayout(
                        index=index,
                        width=float(parsed_page.width),
                        height=float(parsed_page.height),
                        crop_box=_box(raw_page.cropbox),
                        media_box=_box(raw_page.mediabox),
                        rotation=int(raw_page.get("/Rotate", 0) or 0) % 360,
                        words=words,
                        text="\n".join(
                            " ".join(word.text for word in words if word.line_id == line_id)
                            for line_id in sorted({word.line_id for word in words})
                        ),
                        label=str(page_labels[index]) if index < len(page_labels) else str(index + 1),
                    )
                )
    except PDFExtractionError:
        raise
    except Exception as exc:
        raise PDFExtractionError(f"cannot read PDF: {resolved}: {exc}") from exc
    return DocumentLayout(path=str(resolved), sha256=digest, pages=tuple(pages))
