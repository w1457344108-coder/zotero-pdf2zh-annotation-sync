from __future__ import annotations

from dataclasses import dataclass

from .geometry import Box, PageTransform
from .pdf_extract import PageLayout


def _language_counts(text: str) -> tuple[int, int]:
    cjk = sum("\u3400" <= char <= "\u9fff" for char in text)
    latin = sum(("a" <= char.lower() <= "z") for char in text)
    return cjk, latin


@dataclass(frozen=True)
class DualLayout:
    split_x: float
    translated_side: str
    english_side: str
    translated_box: Box
    english_box: Box
    translated_to_target: PageTransform
    english_to_target: PageTransform
    confidence: float


def detect_dual_layout(page: PageLayout) -> DualLayout | None:
    if page.width < page.height * 1.25:
        return None
    split = page.width / 2.0
    left_text = " ".join(word.text for word in page.words if (word.x0 + word.x1) / 2.0 < split)
    right_text = " ".join(word.text for word in page.words if (word.x0 + word.x1) / 2.0 >= split)
    left_cjk, left_latin = _language_counts(left_text)
    right_cjk, right_latin = _language_counts(right_text)
    if left_cjk + left_latin < 4 or right_cjk + right_latin < 4:
        return None
    left_chinese = left_cjk / max(1, left_cjk + left_latin)
    right_chinese = right_cjk / max(1, right_cjk + right_latin)
    separation = abs(left_chinese - right_chinese)
    if separation < 0.18:
        return None
    translated_side = "left" if left_chinese > right_chinese else "right"
    english_side = "right" if translated_side == "left" else "left"
    left_box = Box(0.0, 0.0, split, page.height)
    right_box = Box(split, 0.0, page.width, page.height)
    translated_box = left_box if translated_side == "left" else right_box
    english_box = right_box if english_side == "right" else left_box
    target_box = Box(0.0, 0.0, split, page.height)
    return DualLayout(
        split_x=split,
        translated_side=translated_side,
        english_side=english_side,
        translated_box=translated_box,
        english_box=english_box,
        translated_to_target=PageTransform.from_boxes(translated_box, target_box, source_rotation=page.rotation),
        english_to_target=PageTransform.from_boxes(english_box, target_box, source_rotation=page.rotation),
        confidence=min(1.0, 0.6 + separation * 0.4),
    )
