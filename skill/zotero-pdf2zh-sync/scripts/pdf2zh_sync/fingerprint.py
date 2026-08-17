from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256
import re
import unicodedata

from .pdf_extract import PageLayout


TOKEN_RE = re.compile(r"[a-zA-Z]+(?:[-'][a-zA-Z]+)*|\d+(?:[./:-]\d+)*|[\u3400-\u9fff]+")
DOI_RE = re.compile(r"10\.\d{4,9}/[-._;()/:a-z0-9]+", re.IGNORECASE)


def normalize_text(text: str) -> str:
    normalized = unicodedata.normalize("NFKC", text).lower()
    return " ".join(TOKEN_RE.findall(normalized))


@dataclass(frozen=True)
class PageFingerprint:
    page_index: int
    normalized_text: str
    tokens: tuple[str, ...]
    anchors: tuple[str, ...]
    numbers: tuple[str, ...]
    width: float
    height: float
    rotation: int
    text_hash: str


def fingerprint_page(page: PageLayout) -> PageFingerprint:
    normalized = normalize_text(page.text)
    tokens = tuple(TOKEN_RE.findall(normalized))
    numbers = tuple(sorted({token for token in tokens if any(char.isdigit() for char in token)}))
    anchors: set[str] = set(numbers)
    anchors.update(match.lower().rstrip(".,;") for match in DOI_RE.findall(page.text))
    for token in TOKEN_RE.findall(unicodedata.normalize("NFKC", page.text)):
        if len(token) >= 7 or (len(token) >= 2 and token.isupper()):
            anchors.add(token.lower())
    return PageFingerprint(
        page_index=page.index,
        normalized_text=normalized,
        tokens=tokens,
        anchors=tuple(sorted(anchors)),
        numbers=numbers,
        width=page.width,
        height=page.height,
        rotation=page.rotation,
        text_hash=sha256(normalized.encode("utf-8")).hexdigest(),
    )
