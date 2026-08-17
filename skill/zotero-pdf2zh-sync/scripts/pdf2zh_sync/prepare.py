from __future__ import annotations

from dataclasses import replace
from hashlib import sha256
import json
from typing import Any, Mapping

from .fingerprint import fingerprint_page
from .models import (
    PROTOCOL_VERSION,
    AnnotationSnapshot,
    AttachmentSnapshot,
    MappingResult,
    NoteSnapshot,
    SyncPlan,
)
from .page_align import align_pages
from .pdf_extract import extract_document
from .planner import MappingState, SnapshotContext, build_plan
from .text_map import map_coordinate_annotation, map_text_annotation


def _stable_hash(value: object) -> str:
    serialized = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), default=str)
    return sha256(serialized.encode("utf-8")).hexdigest()


def _tags(value: object) -> list[str]:
    if not isinstance(value, (list, tuple)):
        return []
    result = []
    for tag in value:
        if isinstance(tag, str):
            result.append(tag)
        elif isinstance(tag, Mapping):
            name = tag.get("tag", tag.get("name"))
            if name is not None:
                result.append(str(name))
    return result


def _relations(value: object) -> dict[str, list[str]]:
    if not isinstance(value, Mapping):
        return {}
    result: dict[str, list[str]] = {}
    for predicate, raw_values in value.items():
        values = raw_values if isinstance(raw_values, (list, tuple)) else [raw_values]
        result[str(predicate)] = [str(item) for item in values if item is not None]
    return result


def _position(value: object) -> Mapping[str, object]:
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except json.JSONDecodeError as exc:
            raise ValueError("annotation position is invalid JSON") from exc
    if not isinstance(value, Mapping):
        raise ValueError("annotation position must be an object")
    return value


def _annotation(raw: Mapping[str, Any], attachment_key: str) -> AnnotationSnapshot:
    annotation_type = raw.get("annotationType", raw.get("type"))
    normalized = {
        "key": raw.get("key"),
        "attachmentKey": attachment_key,
        "annotationType": annotation_type,
        "text": raw.get("text", ""),
        "comment": raw.get("comment", ""),
        "color": raw.get("color", ""),
        "pageLabel": raw.get("pageLabel", ""),
        "position": _position(raw.get("position", {})),
        "tags": _tags(raw.get("tags", [])),
        "relations": _relations(raw.get("relations", {})),
        "version": raw.get("version", 0),
        "fingerprint": raw.get("fingerprint") or _stable_hash(raw),
        "dateModified": raw.get("dateModified", ""),
    }
    if not normalized["key"] or not annotation_type:
        raise ValueError("annotation snapshot is missing key or type")
    return AnnotationSnapshot.from_dict(normalized)


def _attachment(raw: Mapping[str, Any], *, writable: bool) -> AttachmentSnapshot:
    normalized = {
        "key": raw.get("key"),
        "parentKey": raw.get("parentKey"),
        "libraryID": raw.get("libraryID", 0),
        "title": raw.get("title", ""),
        "filePath": raw.get("filePath", ""),
        "contentType": raw.get("contentType", ""),
        "version": raw.get("version", 0),
        "fingerprint": raw.get("fingerprint") or _stable_hash(
            {key: raw.get(key) for key in ("key", "parentKey", "libraryID", "version", "filePath")}
        ),
        "writable": writable,
    }
    if not normalized["key"] or not normalized["parentKey"]:
        raise ValueError("attachment snapshot is missing key or parent")
    return AttachmentSnapshot.from_dict(normalized)


def parse_snapshot(payload: Mapping[str, Any]) -> SnapshotContext:
    if int(payload.get("protocolVersion", -1)) != PROTOCOL_VERSION:
        raise ValueError("snapshot protocol version is incompatible")
    raw_source, raw_target = payload.get("source"), payload.get("target")
    if not isinstance(raw_source, Mapping) or not isinstance(raw_target, Mapping):
        raise ValueError("snapshot must contain source and target attachments")
    writable = bool(payload.get("writable", False))
    source = _attachment(raw_source, writable=writable)
    target = _attachment(raw_target, writable=writable)
    if source.parent_key != target.parent_key:
        raise ValueError("source and target must have the same parent")
    if source.library_id != target.library_id:
        raise ValueError("source and target must have the same library")

    raw_source_annotations = raw_source.get("annotations", [])
    raw_target_annotations = raw_target.get("annotations", [])
    if not isinstance(raw_source_annotations, (list, tuple)) or not isinstance(raw_target_annotations, (list, tuple)):
        raise ValueError("attachment annotations must be arrays")
    source_annotations = tuple(_annotation(item, source.key) for item in raw_source_annotations)
    target_annotations = tuple(_annotation(item, target.key) for item in raw_target_annotations)

    notes = []
    for raw in payload.get("notes", []) or []:
        if not isinstance(raw, Mapping) or not raw.get("key"):
            continue
        notes.append(
            NoteSnapshot(
                str(raw["key"]),
                str(raw.get("html", raw.get("note", ""))),
                int(raw.get("version", 0)),
                str(raw.get("fingerprint") or _stable_hash(raw)),
            )
        )

    states = []
    for raw in payload.get("mappingStates", []) or []:
        if not isinstance(raw, Mapping):
            continue
        required = (raw.get("sourceKey"), raw.get("targetKey"), raw.get("sourceFingerprint"), raw.get("targetFingerprint"))
        if all(required):
            states.append(MappingState(*(str(value) for value in required)))

    snapshot_material = {
        "writable": writable,
        "source": raw_source,
        "target": raw_target,
        "notes": payload.get("notes", []),
        "mappingStates": payload.get("mappingStates", []),
    }
    return SnapshotContext(
        source=source,
        target=target,
        source_annotations=source_annotations,
        target_annotations=target_annotations,
        notes=tuple(notes),
        mapping_states=tuple(states),
        snapshot_fingerprint=_stable_hash(snapshot_material),
    )


def prepare_sync(snapshot: SnapshotContext) -> SyncPlan:
    source_document = extract_document(snapshot.source.file_path)
    target_document = extract_document(snapshot.target.file_path)
    alignment = align_pages(
        [fingerprint_page(page) for page in source_document.pages],
        [fingerprint_page(page) for page in target_document.pages],
    )
    evidence = {
        "identityVerified": alignment.identity_verified,
        "alignmentConfidence": alignment.confidence,
        "alignmentReasons": list(alignment.reasons),
        "pagePairs": [
            {"source": pair.source, "target": pair.target, "score": pair.score, "evidence": list(pair.evidence)}
            for pair in alignment.pairs
        ],
        "sourcePDFSHA256": source_document.sha256,
        "targetPDFSHA256": target_document.sha256,
    }
    if not alignment.identity_verified:
        return SyncPlan.new(
            source_key=snapshot.source.key,
            target_key=snapshot.target.key,
            parent_key=snapshot.source.parent_key,
            snapshot_fingerprint=snapshot.snapshot_fingerprint,
            operations=(),
            decisions=(),
            blocked=({"code": "pdf_identity_failed", "reasons": list(alignment.reasons)},),
            evidence=evidence,
        )

    pair_by_source = {pair.source: pair for pair in alignment.pairs}
    mappings: list[MappingResult] = []
    planning_annotations = []
    for annotation in snapshot.source_annotations:
        try:
            source_page_index = int(annotation.position.get("pageIndex", -1))
        except (TypeError, ValueError):
            source_page_index = -1
        pair = pair_by_source.get(source_page_index)
        if not pair:
            mappings.append(MappingResult(annotation.key, "blocked", (), ("annotated source page has no verified target page",)))
            planning_annotations.append(annotation)
            continue
        source_page = source_document.pages[pair.source]
        target_page = target_document.pages[pair.target]
        if annotation.annotation_type in {"highlight", "underline"}:
            result = map_text_annotation(annotation, source_page, target_page, page_confidence=pair.score)
        else:
            result = map_coordinate_annotation(annotation, source_page, target_page, page_confidence=pair.score)
        mappings.append(result)
        planning_annotations.append(replace(annotation, page_label=target_page.label or str(target_page.index + 1)))

    planning_snapshot = replace(snapshot, source_annotations=tuple(planning_annotations))
    return replace(build_plan(planning_snapshot, mappings), evidence=evidence)
