import pytest

from pdf2zh_sync.dual import detect_dual_layout
from pdf2zh_sync.geometry import Box, PageTransform, TransformError
from pdf2zh_sync.pdf_extract import PageLayout, Word


def word(text: str, x0: float, x1: float) -> Word:
    return Word(text=text, x0=x0, top=100, x1=x1, bottom=112, line_id=0)


def page(words, width=1190.56):
    return PageLayout(
        index=0,
        width=width,
        height=841.89,
        crop_box=Box(0, 0, width, 841.89),
        media_box=Box(0, 0, width, 841.89),
        rotation=0,
        words=tuple(words),
        text=" ".join(item.text for item in words),
    )


def test_dual_chinese_left_detects_english_right_transform():
    layout = detect_dual_layout(
        page([word("这是中文内容", 40, 160), word("更多中文说明", 200, 310), word("Introduction", 650, 730), word("Results", 760, 810)])
    )
    assert layout is not None
    assert layout.translated_side == "left"
    assert layout.english_side == "right"
    mapped = layout.english_to_target.map_rect((650, 100, 710, 120))
    assert mapped == pytest.approx((54.72, 100, 114.72, 120), abs=0.2)


def test_dual_chinese_right_is_detected():
    layout = detect_dual_layout(
        page([word("Introduction", 40, 120), word("Results", 180, 230), word("这是中文内容", 650, 770), word("更多中文说明", 810, 930)])
    )
    assert layout is not None
    assert layout.translated_side == "right"
    assert layout.english_side == "left"


def test_page_transform_maps_rect_path_and_rejects_bounds():
    transform = PageTransform.from_boxes(Box(0, 0, 1000, 500), Box(0, 0, 500, 1000))
    assert transform.map_rect((100, 100, 300, 200)) == pytest.approx((50, 200, 150, 400))
    assert transform.map_path((100, 100, 200, 150)) == pytest.approx((50, 200, 100, 300))
    with pytest.raises(TransformError, match="outside"):
        transform.map_rect((-10, 0, 20, 20))
