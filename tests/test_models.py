import json

import pytest

from pdf2zh_sync.models import (
    AnnotationSnapshot,
    DecisionRequest,
    MappingCandidate,
    Operation,
    SchemaError,
    SyncPlan,
)


VALID_ANNOTATION = {
    "key": "ABCD1234",
    "attachmentKey": "SOURCE01",
    "annotationType": "highlight",
    "text": "测试文本",
    "comment": "中文批注",
    "color": "#ffd400",
    "pageLabel": "2",
    "position": {"pageIndex": 1, "rects": [[72, 700, 140, 712]]},
    "tags": ["重点"],
    "relations": {"urn:pdf2zh-sync:target": ["zotero://select/library/items/TARGET01"]},
    "version": 3,
    "fingerprint": "source-fingerprint",
    "dateModified": "2026-08-17T09:00:00Z",
}


def test_unknown_annotation_field_is_rejected():
    with pytest.raises(SchemaError, match="unknown fields"):
        AnnotationSnapshot.from_dict({**VALID_ANNOTATION, "unexpected": True})


def test_annotation_round_trip_is_canonical_and_immutable():
    annotation = AnnotationSnapshot.from_dict(VALID_ANNOTATION)
    assert annotation.annotation_type == "highlight"
    assert annotation.tags == ("重点",)
    assert annotation.to_dict() == VALID_ANNOTATION
    assert annotation.canonical_hash == annotation.canonical_hash
    with pytest.raises(Exception):
        annotation.key = "OTHER"


def test_sync_plan_round_trip_preserves_operations_and_decisions():
    candidate = MappingCandidate(
        page_index=1,
        text="English phrase",
        position={"pageIndex": 1, "rects": [[72, 700, 140, 712]]},
        score=0.91,
        evidence=("unique",),
    )
    plan = SyncPlan.new(
        source_key="SOURCE01",
        target_key="TARGET01",
        parent_key="PARENT01",
        snapshot_fingerprint="snapshot-hash",
        operations=(Operation("create_annotation", None, None, {"candidate": candidate.to_dict()}),),
        decisions=(DecisionRequest("ambiguous_text", "ABCD1234", None, "Choose", (candidate,), ("candidate:0", "skip")),),
        blocked=(),
    )
    restored = SyncPlan.from_dict(json.loads(json.dumps(plan.to_dict(), ensure_ascii=False)))
    assert restored == plan
    assert restored.status == "needs_confirmation"


@pytest.mark.parametrize("annotation_type", ["highlight", "underline", "note", "image", "ink", "text"])
def test_all_zotero_annotation_types_are_accepted(annotation_type):
    annotation = AnnotationSnapshot.from_dict({**VALID_ANNOTATION, "annotationType": annotation_type})
    assert annotation.annotation_type == annotation_type


def test_unknown_operation_type_is_rejected():
    with pytest.raises(SchemaError, match="operation type"):
        Operation.from_dict({"type": "execute_script", "itemKey": None, "expectedFingerprint": None, "payload": {}})
