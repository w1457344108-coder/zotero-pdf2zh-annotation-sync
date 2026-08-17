from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from hashlib import sha256
import json
from types import MappingProxyType
from typing import Any, Literal, Mapping
from uuid import uuid4


PROTOCOL_VERSION = 1
ANNOTATION_TYPES = frozenset({"highlight", "underline", "note", "image", "ink", "text"})
OPERATION_TYPES = frozenset({"create_annotation", "update_annotation", "delete_annotation", "link_annotations", "update_note"})


class SchemaError(ValueError):
    pass


def _strict(data: Mapping[str, Any], allowed: set[str], required: set[str], name: str) -> None:
    if not isinstance(data, Mapping):
        raise SchemaError(f"{name} must be an object")
    unknown = set(data) - allowed
    if unknown:
        raise SchemaError(f"{name} has unknown fields: {', '.join(sorted(unknown))}")
    missing = required - set(data)
    if missing:
        raise SchemaError(f"{name} is missing fields: {', '.join(sorted(missing))}")


def _mapping(value: object, name: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping):
        raise SchemaError(f"{name} must be an object")
    return MappingProxyType({str(key): _freeze(item) for key, item in value.items()})


def _freeze(value: object) -> object:
    if isinstance(value, Mapping):
        return MappingProxyType({str(key): _freeze(item) for key, item in value.items()})
    if isinstance(value, (list, tuple)):
        return tuple(_freeze(item) for item in value)
    return value


def _thaw(value: object) -> object:
    if isinstance(value, Mapping):
        return {str(key): _thaw(item) for key, item in value.items()}
    if isinstance(value, tuple):
        return [_thaw(item) for item in value]
    return value


def _canonical_hash(value: object) -> str:
    payload = json.dumps(_thaw(value), ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return sha256(payload.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class AnnotationSnapshot:
    key: str
    attachment_key: str
    annotation_type: Literal["highlight", "underline", "note", "image", "ink", "text"]
    text: str
    comment: str
    color: str
    page_label: str
    position: Mapping[str, Any]
    tags: tuple[str, ...]
    relations: Mapping[str, tuple[str, ...]]
    version: int
    fingerprint: str
    date_modified: str

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "AnnotationSnapshot":
        fields = {
            "key", "attachmentKey", "annotationType", "text", "comment", "color", "pageLabel",
            "position", "tags", "relations", "version", "fingerprint", "dateModified",
        }
        _strict(data, fields, fields, "annotation")
        annotation_type = str(data["annotationType"])
        if annotation_type not in ANNOTATION_TYPES:
            raise SchemaError(f"unknown annotation type: {annotation_type}")
        tags = data["tags"]
        if not isinstance(tags, (list, tuple)) or not all(isinstance(tag, str) for tag in tags):
            raise SchemaError("annotation tags must be strings")
        relations_raw = data["relations"]
        if not isinstance(relations_raw, Mapping):
            raise SchemaError("annotation relations must be an object")
        relations: dict[str, tuple[str, ...]] = {}
        for predicate, values in relations_raw.items():
            if not isinstance(values, (list, tuple)) or not all(isinstance(value, str) for value in values):
                raise SchemaError("annotation relation values must be string arrays")
            relations[str(predicate)] = tuple(values)
        return cls(
            key=str(data["key"]),
            attachment_key=str(data["attachmentKey"]),
            annotation_type=annotation_type,  # type: ignore[arg-type]
            text=str(data["text"] or ""),
            comment=str(data["comment"] or ""),
            color=str(data["color"] or ""),
            page_label=str(data["pageLabel"] or ""),
            position=_mapping(data["position"], "annotation position"),
            tags=tuple(tags),
            relations=MappingProxyType(relations),
            version=int(data["version"]),
            fingerprint=str(data["fingerprint"]),
            date_modified=str(data["dateModified"]),
        )

    def to_dict(self) -> dict[str, object]:
        return {
            "key": self.key,
            "attachmentKey": self.attachment_key,
            "annotationType": self.annotation_type,
            "text": self.text,
            "comment": self.comment,
            "color": self.color,
            "pageLabel": self.page_label,
            "position": _thaw(self.position),
            "tags": list(self.tags),
            "relations": {key: list(values) for key, values in self.relations.items()},
            "version": self.version,
            "fingerprint": self.fingerprint,
            "dateModified": self.date_modified,
        }

    @property
    def canonical_hash(self) -> str:
        return _canonical_hash(self.to_dict())


@dataclass(frozen=True)
class AttachmentSnapshot:
    key: str
    parent_key: str
    library_id: int
    title: str
    file_path: str
    content_type: str
    version: int
    fingerprint: str
    writable: bool

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "AttachmentSnapshot":
        fields = {"key", "parentKey", "libraryID", "title", "filePath", "contentType", "version", "fingerprint", "writable"}
        _strict(data, fields, fields, "attachment")
        return cls(
            key=str(data["key"]),
            parent_key=str(data["parentKey"]),
            library_id=int(data["libraryID"]),
            title=str(data["title"]),
            file_path=str(data["filePath"]),
            content_type=str(data["contentType"]),
            version=int(data["version"]),
            fingerprint=str(data["fingerprint"]),
            writable=bool(data["writable"]),
        )

    def to_dict(self) -> dict[str, object]:
        return {
            "key": self.key,
            "parentKey": self.parent_key,
            "libraryID": self.library_id,
            "title": self.title,
            "filePath": self.file_path,
            "contentType": self.content_type,
            "version": self.version,
            "fingerprint": self.fingerprint,
            "writable": self.writable,
        }


@dataclass(frozen=True)
class NoteSnapshot:
    key: str
    html: str
    version: int
    fingerprint: str

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "NoteSnapshot":
        fields = {"key", "html", "version", "fingerprint"}
        _strict(data, fields, fields, "note")
        return cls(str(data["key"]), str(data["html"]), int(data["version"]), str(data["fingerprint"]))

    def to_dict(self) -> dict[str, object]:
        return {"key": self.key, "html": self.html, "version": self.version, "fingerprint": self.fingerprint}


@dataclass(frozen=True)
class MappingCandidate:
    page_index: int
    text: str
    position: Mapping[str, Any]
    score: float
    evidence: tuple[str, ...]

    def __post_init__(self) -> None:
        object.__setattr__(self, "position", _mapping(self.position, "candidate position"))
        object.__setattr__(self, "evidence", tuple(str(item) for item in self.evidence))
        if not 0.0 <= self.score <= 1.0:
            raise SchemaError("candidate score must be between 0 and 1")

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "MappingCandidate":
        fields = {"pageIndex", "text", "position", "score", "evidence"}
        _strict(data, fields, fields, "mapping candidate")
        evidence = data["evidence"]
        if not isinstance(evidence, (list, tuple)):
            raise SchemaError("candidate evidence must be an array")
        return cls(int(data["pageIndex"]), str(data["text"]), data["position"], float(data["score"]), tuple(str(x) for x in evidence))

    def to_dict(self) -> dict[str, object]:
        return {
            "pageIndex": self.page_index,
            "text": self.text,
            "position": _thaw(self.position),
            "score": self.score,
            "evidence": list(self.evidence),
        }


@dataclass(frozen=True)
class MappingResult:
    source_key: str
    status: Literal["automatic", "needs_confirmation", "blocked"]
    candidates: tuple[MappingCandidate, ...]
    reasons: tuple[str, ...] = ()

    @property
    def selected(self) -> MappingCandidate | None:
        return self.candidates[0] if self.status == "automatic" and self.candidates else None


@dataclass(frozen=True)
class Operation:
    type: Literal["create_annotation", "update_annotation", "delete_annotation", "link_annotations", "update_note"]
    item_key: str | None
    expected_fingerprint: str | None
    payload: Mapping[str, Any]

    def __post_init__(self) -> None:
        if self.type not in OPERATION_TYPES:
            raise SchemaError(f"unknown operation type: {self.type}")
        object.__setattr__(self, "payload", _mapping(self.payload, "operation payload"))

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "Operation":
        fields = {"type", "itemKey", "expectedFingerprint", "payload"}
        _strict(data, fields, fields, "operation")
        operation_type = str(data["type"])
        if operation_type not in OPERATION_TYPES:
            raise SchemaError(f"unknown operation type: {operation_type}")
        item_key = None if data["itemKey"] is None else str(data["itemKey"])
        expected = None if data["expectedFingerprint"] is None else str(data["expectedFingerprint"])
        return cls(operation_type, item_key, expected, data["payload"])  # type: ignore[arg-type]

    def to_dict(self) -> dict[str, object]:
        return {
            "type": self.type,
            "itemKey": self.item_key,
            "expectedFingerprint": self.expected_fingerprint,
            "payload": _thaw(self.payload),
        }


@dataclass(frozen=True)
class DecisionRequest:
    kind: str
    source_key: str | None
    target_key: str | None
    message: str
    candidates: tuple[MappingCandidate, ...]
    choices: tuple[str, ...]
    context: Mapping[str, Any] = MappingProxyType({})

    def __post_init__(self) -> None:
        object.__setattr__(self, "context", _mapping(self.context, "decision context"))

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "DecisionRequest":
        fields = {"kind", "sourceKey", "targetKey", "message", "candidates", "choices", "context"}
        _strict(data, fields, fields - {"context"}, "decision")
        candidates = data["candidates"]
        choices = data["choices"]
        if not isinstance(candidates, (list, tuple)) or not isinstance(choices, (list, tuple)):
            raise SchemaError("decision candidates and choices must be arrays")
        return cls(
            str(data["kind"]),
            None if data["sourceKey"] is None else str(data["sourceKey"]),
            None if data["targetKey"] is None else str(data["targetKey"]),
            str(data["message"]),
            tuple(MappingCandidate.from_dict(item) for item in candidates),
            tuple(str(item) for item in choices),
            data.get("context", {}),
        )

    def to_dict(self) -> dict[str, object]:
        return {
            "kind": self.kind,
            "sourceKey": self.source_key,
            "targetKey": self.target_key,
            "message": self.message,
            "candidates": [candidate.to_dict() for candidate in self.candidates],
            "choices": list(self.choices),
            "context": _thaw(self.context),
        }


@dataclass(frozen=True)
class SyncPlan:
    protocol_version: int
    plan_id: str
    created_at: str
    source_key: str
    target_key: str
    parent_key: str
    snapshot_fingerprint: str
    operations: tuple[Operation, ...]
    decisions: tuple[DecisionRequest, ...]
    blocked: tuple[Mapping[str, Any], ...]
    evidence: Mapping[str, Any] = MappingProxyType({})

    def __post_init__(self) -> None:
        object.__setattr__(self, "evidence", _mapping(self.evidence, "plan evidence"))

    @classmethod
    def new(
        cls,
        *,
        source_key: str,
        target_key: str,
        parent_key: str,
        snapshot_fingerprint: str,
        operations: tuple[Operation, ...],
        decisions: tuple[DecisionRequest, ...],
        blocked: tuple[Mapping[str, Any], ...],
        evidence: Mapping[str, Any] | None = None,
    ) -> "SyncPlan":
        return cls(
            PROTOCOL_VERSION,
            str(uuid4()),
            datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
            source_key,
            target_key,
            parent_key,
            snapshot_fingerprint,
            tuple(operations),
            tuple(decisions),
            tuple(_mapping(item, "blocked item") for item in blocked),
            evidence or {},
        )

    @property
    def status(self) -> str:
        if self.blocked:
            return "blocked"
        if self.decisions:
            return "needs_confirmation"
        return "ready"

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "SyncPlan":
        fields = {
            "protocolVersion", "planId", "createdAt", "sourceKey", "targetKey", "parentKey",
            "snapshotFingerprint", "operations", "decisions", "blocked", "status",
            "evidence",
        }
        _strict(data, fields, fields - {"evidence"}, "sync plan")
        if int(data["protocolVersion"]) != PROTOCOL_VERSION:
            raise SchemaError("unsupported sync plan protocol version")
        operations, decisions, blocked = data["operations"], data["decisions"], data["blocked"]
        if not all(isinstance(value, (list, tuple)) for value in (operations, decisions, blocked)):
            raise SchemaError("plan operations, decisions, and blocked must be arrays")
        plan = cls(
            PROTOCOL_VERSION,
            str(data["planId"]),
            str(data["createdAt"]),
            str(data["sourceKey"]),
            str(data["targetKey"]),
            str(data["parentKey"]),
            str(data["snapshotFingerprint"]),
            tuple(Operation.from_dict(item) for item in operations),
            tuple(DecisionRequest.from_dict(item) for item in decisions),
            tuple(_mapping(item, "blocked item") for item in blocked),
            data.get("evidence", {}),
        )
        if str(data["status"]) != plan.status:
            raise SchemaError("sync plan status does not match its contents")
        return plan

    def to_dict(self) -> dict[str, object]:
        return {
            "protocolVersion": self.protocol_version,
            "planId": self.plan_id,
            "createdAt": self.created_at,
            "sourceKey": self.source_key,
            "targetKey": self.target_key,
            "parentKey": self.parent_key,
            "snapshotFingerprint": self.snapshot_fingerprint,
            "operations": [operation.to_dict() for operation in self.operations],
            "decisions": [decision.to_dict() for decision in self.decisions],
            "blocked": [_thaw(item) for item in self.blocked],
            "status": self.status,
            "evidence": _thaw(self.evidence),
        }
