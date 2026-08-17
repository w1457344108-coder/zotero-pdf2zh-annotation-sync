import pytest

from pdf2zh_sync.geometry import Box
from pdf2zh_sync.models import AnnotationSnapshot
from pdf2zh_sync.pdf_extract import PageLayout, Word
from pdf2zh_sync.text_map import map_coordinate_annotation, map_text_annotation


def make_word(text, x0, top, x1, bottom, line):
    return Word(text=text, x0=x0, top=top, x1=x1, bottom=bottom, line_id=line)


def make_page(words, width=595.28, height=841.89):
    return PageLayout(
        index=0,
        width=width,
        height=height,
        crop_box=Box(0, 0, width, height),
        media_box=Box(0, 0, width, height),
        rotation=0,
        words=tuple(words),
        text=" ".join(word.text for word in words),
    )


def annotation(annotation_type="highlight", text="该系统使用三个表格智能体。", position=None):
    if position is None:
        position = {"pageIndex": 0, "rects": [[70, 698, 300, 714]]}
    return AnnotationSnapshot.from_dict(
        {
            "key": "SOURCEANN",
            "attachmentKey": "SOURCE01",
            "annotationType": annotation_type,
            "text": text,
            "comment": "我的中文笔记",
            "color": "#ffd400",
            "pageLabel": "1",
            "position": position,
            "tags": ["重要"],
            "relations": {},
            "version": 1,
            "fingerprint": "fp-source",
            "dateModified": "2026-08-17T09:00:00Z",
        }
    )


TARGET_LINE = [
    make_word("The", 72, 128, 90, 142, 0),
    make_word("system", 94, 128, 132, 142, 0),
    make_word("uses", 136, 128, 160, 142, 0),
    make_word("three", 164, 128, 194, 142, 0),
    make_word("table", 198, 128, 228, 142, 0),
    make_word("agents.", 232, 128, 274, 142, 0),
]


def test_mono_chinese_reflow_returns_confirmation_candidate():
    source = make_page([make_word("该系统使用三个表格智能体。", 72, 128, 260, 142, 0)])
    target = make_page(TARGET_LINE)
    result = map_text_annotation(annotation(), source, target)
    assert result.status == "needs_confirmation"
    assert result.candidates[0].text == "The system uses three table agents."
    assert result.candidates[0].position["pageIndex"] == 0


def test_unique_english_phrase_maps_automatically():
    source = make_page(TARGET_LINE)
    target = make_page(TARGET_LINE)
    result = map_text_annotation(annotation(text="The system uses three table agents."), source, target)
    assert result.status == "automatic"
    assert result.selected.text == "The system uses three table agents."


def test_repeated_sentence_requires_confirmation_without_unique_context():
    first = TARGET_LINE
    second = [make_word(word.text, word.x0, 328, word.x1, 342, 1) for word in TARGET_LINE]
    source = make_page([make_word("The system uses three table agents.", 72, 228, 274, 242, 0)])
    target = make_page(first + second)
    result = map_text_annotation(
        annotation(text="The system uses three table agents.", position={"pageIndex": 0, "rects": [[70, 590, 280, 620]]}),
        source,
        target,
    )
    assert result.status == "needs_confirmation"
    assert len([candidate for candidate in result.candidates if candidate.text == "The system uses three table agents."]) == 2


def test_dual_translated_half_uses_english_half_as_automatic_bridge():
    left = [make_word("该系统使用三个表格智能体。", 72, 128, 274, 142, 0)]
    right = [make_word(word.text, word.x0 + 595.28, word.top, word.x1 + 595.28, word.bottom, 1) for word in TARGET_LINE]
    source = make_page(left + right, width=1190.56)
    target = make_page(TARGET_LINE)
    result = map_text_annotation(annotation(), source, target)
    assert result.status == "automatic"
    assert "dual English panel" in " ".join(result.selected.evidence)


@pytest.mark.parametrize("annotation_type", ["note", "image", "text"])
def test_coordinate_rect_annotations_map_and_preserve_user_content(annotation_type):
    source = make_page([])
    target = make_page([], width=500, height=1000)
    item = annotation(annotation_type, position={"pageIndex": 0, "rects": [[100, 100, 200, 200]], "fontSize": 12})
    result = map_coordinate_annotation(item, source, target)
    assert result.status == "automatic"
    assert result.selected.position["rects"][0] == pytest.approx([84.0, 118.78, 168.0, 237.56], abs=0.2)
    assert result.selected.position["pageIndex"] == 0
    if annotation_type == "image":
        assert result.selected.position["regenerateImagePreview"] is True


def test_ink_maps_every_point_and_width():
    source = make_page([])
    target = make_page([], width=297.64, height=420.945)
    item = annotation("ink", position={"pageIndex": 0, "paths": [[100, 100, 200, 200]], "width": 4})
    result = map_coordinate_annotation(item, source, target)
    assert result.status == "automatic"
    assert result.selected.position["paths"][0] == pytest.approx([50, 50, 100, 100], abs=0.1)
    assert result.selected.position["width"] == pytest.approx(2.0)
