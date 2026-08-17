from __future__ import annotations

from dataclasses import replace
from math import hypot, sqrt
from typing import Iterable, Mapping

from .dual import DualLayout, detect_dual_layout
from .fingerprint import normalize_text
from .geometry import PageTransform, TransformError
from .models import AnnotationSnapshot, MappingCandidate, MappingResult
from .pdf_extract import PageLayout, Word


def _sequence(value: object) -> tuple:
    return tuple(value) if isinstance(value, (list, tuple)) else ()


def _rects(position: Mapping[str, object]) -> tuple[tuple[float, float, float, float], ...]:
    result = []
    for rect in _sequence(position.get("rects")):
        values = _sequence(rect)
        if len(values) == 4:
            result.append(tuple(float(value) for value in values))
    return tuple(result)


def _overlap_area(left: tuple[float, float, float, float], right: tuple[float, float, float, float]) -> float:
    width = max(0.0, min(left[2], right[2]) - max(left[0], right[0]))
    height = max(0.0, min(left[3], right[3]) - max(left[1], right[1]))
    return width * height


def _word_rect(word: Word, page: PageLayout) -> tuple[float, float, float, float]:
    return word.pdf_rect(page.height)


def _merge_word_rects(words: Iterable[Word], page: PageLayout) -> list[list[float]]:
    grouped: dict[int, list[Word]] = {}
    for word in words:
        grouped.setdefault(word.line_id, []).append(word)
    rects: list[list[float]] = []
    for line_id in sorted(grouped):
        line = grouped[line_id]
        boxes = [_word_rect(word, page) for word in line]
        rects.append([min(box[0] for box in boxes), min(box[1] for box in boxes), max(box[2] for box in boxes), max(box[3] for box in boxes)])
    return rects


def _words_in_rect(page: PageLayout, rect: tuple[float, float, float, float], *, padding: float = 1.5) -> list[Word]:
    expanded = (rect[0] - padding, rect[1] - padding, rect[2] + padding, rect[3] + padding)
    return [word for word in page.words if _overlap_area(_word_rect(word, page), expanded) > 0]


def _line_candidates(page: PageLayout, mapped_rects: tuple[tuple[float, float, float, float], ...]) -> list[MappingCandidate]:
    candidates: list[MappingCandidate] = []
    lines = sorted({word.line_id for word in page.words})
    for line_id in lines:
        line_words = [word for word in page.words if word.line_id == line_id]
        line_boxes = [_word_rect(word, page) for word in line_words]
        line_rect = (
            min(box[0] for box in line_boxes),
            min(box[1] for box in line_boxes),
            max(box[2] for box in line_boxes),
            max(box[3] for box in line_boxes),
        )
        best_score = 0.0
        best_words: list[Word] = []
        for mapped in mapped_rects:
            selected = _words_in_rect(page, mapped, padding=2.0)
            selected = [word for word in selected if word.line_id == line_id]
            mapped_center = ((mapped[0] + mapped[2]) / 2.0, (mapped[1] + mapped[3]) / 2.0)
            line_center = ((line_rect[0] + line_rect[2]) / 2.0, (line_rect[1] + line_rect[3]) / 2.0)
            normalized_distance = hypot(mapped_center[0] - line_center[0], mapped_center[1] - line_center[1]) / max(page.width, page.height)
            vertical_overlap = max(0.0, min(mapped[3], line_rect[3]) - max(mapped[1], line_rect[1])) / max(1.0, line_rect[3] - line_rect[1])
            horizontal_overlap = max(0.0, min(mapped[2], line_rect[2]) - max(mapped[0], line_rect[0])) / max(1.0, min(mapped[2] - mapped[0], line_rect[2] - line_rect[0]))
            score = max(0.0, 0.52 * vertical_overlap + 0.28 * horizontal_overlap + 0.20 * (1.0 - min(1.0, normalized_distance * 4)))
            if score > best_score:
                best_score = score
                best_words = selected or line_words
        if best_score >= 0.10:
            candidates.append(
                MappingCandidate(
                    page_index=page.index,
                    text=" ".join(word.text for word in best_words),
                    position={"pageIndex": page.index, "rects": _merge_word_rects(best_words, page)},
                    score=min(1.0, best_score),
                    evidence=("page transform", "reading-order geometry"),
                )
            )
    return candidates


def _exact_candidates(annotation_text: str, page: PageLayout) -> list[MappingCandidate]:
    wanted = normalize_text(annotation_text).split()
    if not wanted:
        return []
    words = list(page.words)
    normalized_words = [normalize_text(word.text) for word in words]
    candidates: list[MappingCandidate] = []
    for start in range(len(words)):
        accumulated: list[str] = []
        for end in range(start, min(len(words), start + len(wanted) + 4)):
            accumulated.extend(normalized_words[end].split())
            if accumulated == wanted:
                selected = words[start : end + 1]
                candidates.append(
                    MappingCandidate(
                        page_index=page.index,
                        text=" ".join(word.text for word in selected),
                        position={"pageIndex": page.index, "rects": _merge_word_rects(selected, page)},
                        score=0.98,
                        evidence=("exact normalized English text", "continuous word range"),
                    )
                )
                break
            if len(accumulated) >= len(wanted) or accumulated != wanted[: len(accumulated)]:
                break
    return candidates


def _deduplicate(candidates: Iterable[MappingCandidate]) -> list[MappingCandidate]:
    seen: set[tuple[str, str]] = set()
    result = []
    for candidate in sorted(
        candidates,
        key=lambda item: ("exact normalized English text" in item.evidence, item.score),
        reverse=True,
    ):
        key = (normalize_text(candidate.text), repr(candidate.position.get("rects")))
        if key not in seen:
            seen.add(key)
            result.append(candidate)
    return result


def _transform_for_rect(source: PageLayout, target: PageLayout, rect: tuple[float, float, float, float], dual: DualLayout | None) -> PageTransform:
    if dual:
        center_x = (rect[0] + rect[2]) / 2.0
        if dual.translated_box.x0 <= center_x <= dual.translated_box.x1:
            return dual.translated_to_target
        if dual.english_box.x0 <= center_x <= dual.english_box.x1:
            return dual.english_to_target
        raise TransformError("annotation rectangle crosses the dual-page split")
    return PageTransform.from_boxes(
        source.crop_box,
        target.crop_box,
        source_rotation=source.rotation,
        target_rotation=target.rotation,
    )


def _dual_bridge_text(
    source: PageLayout,
    target: PageLayout,
    source_rect: tuple[float, float, float, float],
    mapped_rect: tuple[float, float, float, float],
    dual: DualLayout,
) -> tuple[str, str]:
    center_x = (source_rect[0] + source_rect[2]) / 2.0
    if not (dual.translated_box.x0 <= center_x <= dual.translated_box.x1):
        return "", ""
    english_rect = (
        dual.english_box.x0 + (mapped_rect[0] / max(1.0, dual.split_x)) * dual.english_box.width,
        mapped_rect[1],
        dual.english_box.x0 + (mapped_rect[2] / max(1.0, dual.split_x)) * dual.english_box.width,
        mapped_rect[3],
    )
    source_words = _words_in_rect(source, english_rect, padding=2.0)
    target_words = _words_in_rect(target, mapped_rect, padding=2.0)
    return " ".join(word.text for word in source_words), " ".join(word.text for word in target_words)


def map_text_annotation(
    annotation: AnnotationSnapshot,
    source_page: PageLayout,
    target_page: PageLayout,
    *,
    page_confidence: float = 1.0,
) -> MappingResult:
    if annotation.annotation_type not in {"highlight", "underline"}:
        return MappingResult(annotation.key, "blocked", (), ("annotation is not text-range based",))
    if page_confidence < 0.30:
        return MappingResult(annotation.key, "blocked", (), ("page identity gate failed",))
    source_rects = _rects(annotation.position)
    if not source_rects:
        return MappingResult(annotation.key, "blocked", (), ("annotation has no usable text rectangles",))
    if not target_page.words:
        return MappingResult(annotation.key, "blocked", (), ("target page has no usable text layer",))

    dual = detect_dual_layout(source_page)
    try:
        mapped_rects = tuple(_transform_for_rect(source_page, target_page, rect, dual).map_rect(rect) for rect in source_rects)
    except TransformError as exc:
        return MappingResult(annotation.key, "blocked", (), (str(exc),))

    exact = _exact_candidates(annotation.text, target_page)
    geometric = _line_candidates(target_page, mapped_rects)
    candidates = _deduplicate([*exact, *geometric])[:5]
    if not candidates:
        return MappingResult(annotation.key, "blocked", (), ("no continuous English word range found",))

    if dual:
        bridge_source, bridge_target = _dual_bridge_text(source_page, target_page, source_rects[0], mapped_rects[0], dual)
        if bridge_source and normalize_text(bridge_source) == normalize_text(bridge_target):
            bridge_match = next((item for item in candidates if normalize_text(item.text) == normalize_text(bridge_target)), None)
            if bridge_match:
                bridged = replace(
                    bridge_match,
                    score=max(bridge_match.score, 0.97),
                    evidence=(*bridge_match.evidence, "dual English panel semantic bridge"),
                )
                remaining = [item for item in candidates if item != bridge_match]
                if page_confidence >= 0.46:
                    return MappingResult(annotation.key, "automatic", (bridged, *remaining), ())
                candidates = [bridged, *remaining]

    exact_matches = [candidate for candidate in candidates if "exact normalized English text" in candidate.evidence]
    if len(exact_matches) == 1 and page_confidence >= 0.46:
        winner = exact_matches[0]
        alternatives = [candidate for candidate in candidates if candidate != winner]
        return MappingResult(annotation.key, "automatic", (winner, *alternatives), ())
    reasons = ("English range requires semantic confirmation",)
    if len(exact_matches) > 1:
        reasons = ("the same English phrase occurs more than once",)
    return MappingResult(annotation.key, "needs_confirmation", tuple(candidates), reasons)


def map_coordinate_annotation(
    annotation: AnnotationSnapshot,
    source_page: PageLayout,
    target_page: PageLayout,
    *,
    page_confidence: float = 1.0,
) -> MappingResult:
    if annotation.annotation_type not in {"note", "image", "ink", "text"}:
        return MappingResult(annotation.key, "blocked", (), ("annotation is not coordinate based",))
    if page_confidence < 0.46:
        return MappingResult(annotation.key, "blocked", (), ("page identity gate failed",))
    dual = detect_dual_layout(source_page)
    position = {key: value for key, value in annotation.position.items()}
    position["pageIndex"] = target_page.index
    try:
        source_rects = _rects(annotation.position)
        if source_rects:
            mapped_rects = []
            for rect in source_rects:
                mapped_rects.append(list(_transform_for_rect(source_page, target_page, rect, dual).map_rect(rect)))
            position["rects"] = mapped_rects
        raw_paths = _sequence(annotation.position.get("paths"))
        if raw_paths:
            mapped_paths = []
            scales = []
            for path in raw_paths:
                values = tuple(float(value) for value in _sequence(path))
                if len(values) < 2:
                    raise TransformError("ink path has no points")
                probe = (values[0], values[1], values[0], values[1])
                transform = _transform_for_rect(source_page, target_page, probe, dual)
                mapped_paths.append(list(transform.map_path(values)))
                scales.append(sqrt((transform.target_box.width / transform.source_box.width) * (transform.target_box.height / transform.source_box.height)))
            position["paths"] = mapped_paths
            if "width" in position:
                position["width"] = float(position["width"]) * sum(scales) / len(scales)
        if "fontSize" in position:
            transform = PageTransform.from_boxes(source_page.crop_box, target_page.crop_box)
            scale = sqrt((transform.target_box.width / transform.source_box.width) * (transform.target_box.height / transform.source_box.height))
            position["fontSize"] = float(position["fontSize"]) * scale
        if annotation.annotation_type == "image":
            position["regenerateImagePreview"] = True
    except (TransformError, TypeError, ValueError) as exc:
        return MappingResult(annotation.key, "blocked", (), (str(exc),))
    if not source_rects and not _sequence(annotation.position.get("paths")):
        return MappingResult(annotation.key, "blocked", (), ("coordinate annotation has no usable geometry",))
    candidate = MappingCandidate(
        page_index=target_page.index,
        text=annotation.text,
        position=position,
        score=page_confidence,
        evidence=("verified page pair", "bounded affine coordinate transform"),
    )
    return MappingResult(annotation.key, "automatic", (candidate,), ())
