from __future__ import annotations

from dataclasses import dataclass
from math import isclose
from typing import Iterable, Mapping

from .models import (
    AnnotationSnapshot,
    AttachmentSnapshot,
    DecisionRequest,
    MappingCandidate,
    MappingResult,
    NoteSnapshot,
    Operation,
    SyncPlan,
)


PRED_TARGET = "urn:pdf2zh-sync:target"
PRED_SOURCE = "urn:pdf2zh-sync:source"
PRED_BATCH = "urn:pdf2zh-sync:batch"


@dataclass(frozen=True)
class MappingState:
    source_key: str
    target_key: str
    source_fingerprint: str
    target_fingerprint: str


@dataclass(frozen=True)
class SnapshotContext:
    source: AttachmentSnapshot
    target: AttachmentSnapshot
    source_annotations: tuple[AnnotationSnapshot, ...]
    target_annotations: tuple[AnnotationSnapshot, ...]
    notes: tuple[NoteSnapshot, ...]
    mapping_states: tuple[MappingState, ...]
    snapshot_fingerprint: str

    def __post_init__(self) -> None:
        if self.source.parent_key != self.target.parent_key:
            raise ValueError("source and target attachments must share a parent item")
        if self.source.library_id != self.target.library_id:
            raise ValueError("source and target attachments must share a library")


def _key_from_uri(uri: str) -> str:
    return uri.rstrip("/").rsplit("/", 1)[-1].rsplit(":", 1)[-1]


def _relation_keys(annotation: AnnotationSnapshot, predicate: str) -> tuple[str, ...]:
    return tuple(_key_from_uri(uri) for uri in annotation.relations.get(predicate, ()))


def _thaw(value: object) -> object:
    if isinstance(value, Mapping):
        return {str(key): _thaw(item) for key, item in value.items()}
    if isinstance(value, tuple):
        return [_thaw(item) for item in value]
    return value


def _annotation_payload(source: AnnotationSnapshot, candidate: MappingCandidate) -> dict[str, object]:
    text = candidate.text if source.annotation_type in {"highlight", "underline"} else source.text
    return {
        "type": source.annotation_type,
        "text": text,
        "comment": source.comment,
        "color": source.color,
        "pageLabel": source.page_label,
        "position": _thaw(candidate.position),
        "tags": list(source.tags),
    }


def _normalized(value: object) -> object:
    if isinstance(value, Mapping):
        return {str(key): _normalized(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_normalized(item) for item in value]
    if isinstance(value, float):
        return round(value, 3)
    return value


def _target_matches(target: AnnotationSnapshot, payload: Mapping[str, object]) -> bool:
    actual = {
        "type": target.annotation_type,
        "text": target.text,
        "comment": target.comment,
        "color": target.color,
        "pageLabel": target.page_label,
        "position": _thaw(target.position),
        "tags": list(target.tags),
    }
    return _normalized(actual) == _normalized(payload)


def _position_bbox(position: Mapping[str, object]) -> tuple[float, float, float, float] | None:
    rects = position.get("rects", ())
    points: list[tuple[float, float]] = []
    if isinstance(rects, (list, tuple)):
        for rect in rects:
            if isinstance(rect, (list, tuple)) and len(rect) == 4:
                points.extend(((float(rect[0]), float(rect[1])), (float(rect[2]), float(rect[3]))))
    paths = position.get("paths", ())
    if isinstance(paths, (list, tuple)):
        for path in paths:
            if isinstance(path, (list, tuple)):
                values = [float(value) for value in path]
                points.extend(zip(values[::2], values[1::2]))
    if not points:
        return None
    return (min(point[0] for point in points), min(point[1] for point in points), max(point[0] for point in points), max(point[1] for point in points))


def _iou(left: tuple[float, float, float, float], right: tuple[float, float, float, float]) -> float:
    intersection_width = max(0.0, min(left[2], right[2]) - max(left[0], right[0]))
    intersection_height = max(0.0, min(left[3], right[3]) - max(left[1], right[1]))
    intersection = intersection_width * intersection_height
    left_area = max(0.0, left[2] - left[0]) * max(0.0, left[3] - left[1])
    right_area = max(0.0, right[2] - right[0]) * max(0.0, right[3] - right[1])
    union = left_area + right_area - intersection
    return intersection / union if union else 0.0


def _overlaps(candidate: MappingCandidate, target: AnnotationSnapshot) -> bool:
    if int(target.position.get("pageIndex", -1)) != candidate.page_index:
        return False
    candidate_bbox = _position_bbox(candidate.position)
    target_bbox = _position_bbox(target.position)
    geometry_overlap = bool(candidate_bbox and target_bbox and _iou(candidate_bbox, target_bbox) >= 0.60)
    text_overlap = bool(candidate.text.strip() and candidate.text.strip().casefold() == target.text.strip().casefold())
    return geometry_overlap or text_overlap


def _decision(
    kind: str,
    source_key: str | None,
    target_key: str | None,
    message: str,
    candidates: tuple[MappingCandidate, ...] = (),
    choices: tuple[str, ...] = ("skip", "cancel"),
    context: Mapping[str, object] | None = None,
) -> DecisionRequest:
    return DecisionRequest(kind, source_key, target_key, message, candidates, choices, context or {})


def build_plan(snapshot: SnapshotContext, mappings: Iterable[MappingResult]) -> SyncPlan:
    if not snapshot.target.writable:
        return SyncPlan.new(
            source_key=snapshot.source.key,
            target_key=snapshot.target.key,
            parent_key=snapshot.source.parent_key,
            snapshot_fingerprint=snapshot.snapshot_fingerprint,
            operations=(),
            decisions=(),
            blocked=({"code": "library_read_only", "message": "target library is read-only"},),
        )

    source_by_key = {item.key: item for item in snapshot.source_annotations}
    target_by_key = {item.key: item for item in snapshot.target_annotations}
    state_by_source = {state.source_key: state for state in snapshot.mapping_states}
    mapping_by_source = {mapping.source_key: mapping for mapping in mappings}
    operations: list[Operation] = []
    decisions: list[DecisionRequest] = []
    blocked: list[Mapping[str, object]] = []

    for state in snapshot.mapping_states:
        if state.source_key not in source_by_key and state.target_key in target_by_key:
            target = target_by_key[state.target_key]
            decisions.append(
                _decision(
                    "source_deleted",
                    state.source_key,
                    state.target_key,
                    "The translated annotation was deleted. Delete its linked English annotation?",
                    choices=("delete_target", "keep_target_unlinked", "skip", "cancel"),
                    context={
                        "operationTemplates": {
                            "delete_target": Operation(
                                "delete_annotation", target.key, target.fingerprint,
                                {"sourceKey": state.source_key, "targetKey": target.key},
                            ).to_dict(),
                            "keep_target_unlinked": Operation(
                                "link_annotations", target.key, target.fingerprint,
                                {"sourceKey": state.source_key, "targetKey": target.key, "mode": "unlink"},
                            ).to_dict(),
                        }
                    },
                )
            )

    for source in snapshot.source_annotations:
        mapping = mapping_by_source.get(source.key)
        if mapping is None:
            blocked.append({"code": "missing_mapping_result", "sourceKey": source.key})
            continue
        if mapping.status == "blocked":
            decisions.append(
                _decision(
                    "blocked_annotation",
                    source.key,
                    None,
                    "This annotation cannot be mapped safely and must be skipped or the run cancelled.",
                    choices=("skip", "cancel"),
                    context={"reasons": list(mapping.reasons)},
                )
            )
            continue
        if mapping.status == "needs_confirmation":
            decisions.append(
                _decision(
                    "ambiguous_mapping",
                    source.key,
                    None,
                    "Select the corresponding English text range or skip this annotation.",
                    mapping.candidates,
                    tuple(f"candidate:{index}" for index in range(len(mapping.candidates))) + ("skip", "cancel"),
                    context={
                        "operationTemplates": {
                            f"candidate:{index}": Operation(
                                "create_annotation", None, None,
                                {
                                    "sourceKey": source.key,
                                    "sourceFingerprint": source.fingerprint,
                                    "targetAttachmentKey": snapshot.target.key,
                                    "annotation": _annotation_payload(source, candidate),
                                },
                            ).to_dict()
                            for index, candidate in enumerate(mapping.candidates)
                        }
                    },
                )
            )
            continue
        candidate = mapping.selected
        if candidate is None:
            blocked.append({"code": "automatic_mapping_without_candidate", "sourceKey": source.key})
            continue
        payload = _annotation_payload(source, candidate)

        linked_keys = _relation_keys(source, PRED_TARGET)
        state = state_by_source.get(source.key)
        if state and state.target_key not in linked_keys:
            linked_keys = (*linked_keys, state.target_key)
        linked = next((target_by_key[key] for key in linked_keys if key in target_by_key), None)
        if linked:
            if _target_matches(linked, payload):
                continue
            if not state:
                decisions.append(
                    _decision(
                        "linked_content_mismatch",
                        source.key,
                        linked.key,
                        "Linked annotations differ but no synchronized baseline is available.",
                        (candidate,),
                        ("use_source", "keep_target", "skip", "cancel"),
                        context={
                            "operationTemplates": {
                                "use_source": Operation(
                                    "update_annotation", linked.key, linked.fingerprint,
                                    {
                                        "sourceKey": source.key,
                                        "targetAttachmentKey": snapshot.target.key,
                                        "annotation": payload,
                                        "sourceFingerprint": source.fingerprint,
                                    },
                                ).to_dict()
                            }
                        },
                    )
                )
                continue
            source_changed = source.fingerprint != state.source_fingerprint
            target_changed = linked.fingerprint != state.target_fingerprint
            if source_changed and target_changed:
                decisions.append(
                    _decision(
                        "concurrent_edit",
                        source.key,
                        linked.key,
                        "Both translated and English annotations changed since the previous sync.",
                        (candidate,),
                        ("use_source", "keep_target", "merge_fields", "skip", "cancel"),
                        context={
                            "operationTemplates": {
                                "use_source": Operation(
                                    "update_annotation", linked.key, linked.fingerprint,
                                    {
                                        "sourceKey": source.key,
                                        "targetAttachmentKey": snapshot.target.key,
                                        "annotation": payload,
                                        "sourceFingerprint": source.fingerprint,
                                    },
                                ).to_dict()
                            }
                        },
                    )
                )
            elif source_changed:
                operations.append(
                    Operation(
                        "update_annotation",
                        linked.key,
                        linked.fingerprint,
                        {
                            "sourceKey": source.key,
                            "targetAttachmentKey": snapshot.target.key,
                            "annotation": payload,
                            "sourceFingerprint": source.fingerprint,
                        },
                    )
                )
            elif target_changed:
                decisions.append(
                    _decision(
                        "target_only_edit",
                        source.key,
                        linked.key,
                        "The English annotation changed while the translated annotation did not.",
                        (candidate,),
                        ("keep_target", "use_source", "skip", "cancel"),
                        context={
                            "operationTemplates": {
                                "use_source": Operation(
                                    "update_annotation", linked.key, linked.fingerprint,
                                    {
                                        "sourceKey": source.key,
                                        "targetAttachmentKey": snapshot.target.key,
                                        "annotation": payload,
                                        "sourceFingerprint": source.fingerprint,
                                    },
                                ).to_dict()
                            }
                        },
                    )
                )
            else:
                blocked.append({"code": "fingerprint_content_inconsistency", "sourceKey": source.key, "targetKey": linked.key})
            continue

        overlaps = [target for target in snapshot.target_annotations if _overlaps(candidate, target)]
        if overlaps:
            overlap = max(overlaps, key=lambda target: _iou(_position_bbox(candidate.position) or (0, 0, 0, 0), _position_bbox(target.position) or (0, 0, 0, 0)))
            has_other_source = bool(_relation_keys(overlap, PRED_SOURCE))
            decisions.append(
                _decision(
                    "translated_source_overlap" if has_other_source else "existing_target_overlap",
                    source.key,
                    overlap.key,
                    "A target annotation already occupies the mapped English range.",
                    (candidate,),
                    ("link_existing", "create_separate", "skip", "cancel"),
                    context={
                        "operationTemplates": {
                            "link_existing": Operation(
                                "link_annotations", overlap.key, overlap.fingerprint,
                                {"sourceKey": source.key, "targetKey": overlap.key, "mode": "link"},
                            ).to_dict(),
                            "create_separate": Operation(
                                "create_annotation", None, None,
                                {
                                    "sourceKey": source.key,
                                    "sourceFingerprint": source.fingerprint,
                                    "targetAttachmentKey": snapshot.target.key,
                                    "annotation": payload,
                                },
                            ).to_dict(),
                        }
                    },
                )
            )
            continue

        operations.append(
            Operation(
                "create_annotation",
                None,
                None,
                {
                    "sourceKey": source.key,
                    "sourceFingerprint": source.fingerprint,
                    "targetAttachmentKey": snapshot.target.key,
                    "annotation": payload,
                },
            )
        )

    return SyncPlan.new(
        source_key=snapshot.source.key,
        target_key=snapshot.target.key,
        parent_key=snapshot.source.parent_key,
        snapshot_fingerprint=snapshot.snapshot_fingerprint,
        operations=tuple(operations),
        decisions=tuple(decisions),
        blocked=tuple(blocked),
    )
