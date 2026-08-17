from dataclasses import replace

import pytest

from pdf2zh_sync.models import AnnotationSnapshot, AttachmentSnapshot, MappingCandidate, MappingResult
from pdf2zh_sync.planner import MappingState, SnapshotContext, build_plan


PRED_TARGET = "urn:pdf2zh-sync:target"
PRED_SOURCE = "urn:pdf2zh-sync:source"


def attachment(key, *, writable=True):
    return AttachmentSnapshot(key, "PARENT01", 1, key, f"C:/tmp/{key}.pdf", "application/pdf", 1, f"fp-{key}", writable)


def ann(key, attachment_key, *, text="English phrase", comment="中文笔记", rect=None, relations=None, fingerprint=None):
    if rect is None:
        rect = [72, 700, 160, 712]
    return AnnotationSnapshot.from_dict(
        {
            "key": key,
            "attachmentKey": attachment_key,
            "annotationType": "highlight",
            "text": text,
            "comment": comment,
            "color": "#ffd400",
            "pageLabel": "1",
            "position": {"pageIndex": 0, "rects": [rect]},
            "tags": ["重要"],
            "relations": relations or {},
            "version": 1,
            "fingerprint": fingerprint or f"fp-{key}",
            "dateModified": "2026-08-17T09:00:00Z",
        }
    )


def candidate(text="English phrase", rect=None):
    return MappingCandidate(0, text, {"pageIndex": 0, "rects": [rect or [72, 700, 160, 712]]}, 0.97, ("unique",))


def mapping(source_key="SOURCEANN", status="automatic"):
    candidates = (candidate(),) if status != "blocked" else ()
    return MappingResult(source_key, status, candidates, () if status != "blocked" else ("no target text",))


def context(source_annotations=(), target_annotations=(), states=(), *, writable=True):
    return SnapshotContext(
        source=attachment("SOURCE01"),
        target=attachment("TARGET01", writable=writable),
        source_annotations=tuple(source_annotations),
        target_annotations=tuple(target_annotations),
        notes=(),
        mapping_states=tuple(states),
        snapshot_fingerprint="snapshot-fp",
    )


def test_new_source_creates_native_target_annotation():
    plan = build_plan(context([ann("SOURCEANN", "SOURCE01")]), [mapping()])
    assert plan.status == "ready"
    assert [operation.type for operation in plan.operations] == ["create_annotation"]
    payload = plan.operations[0].payload
    assert payload["annotation"]["comment"] == "中文笔记"
    assert payload["annotation"]["tags"] == ("重要",)


def test_linked_no_change_rerun_is_idempotent():
    source = ann("SOURCEANN", "SOURCE01", relations={PRED_TARGET: ["zotero://select/library/items/TARGETANN"]})
    target = ann("TARGETANN", "TARGET01", relations={PRED_SOURCE: ["zotero://select/library/items/SOURCEANN"]})
    state = MappingState("SOURCEANN", "TARGETANN", source.fingerprint, target.fingerprint)
    plan = build_plan(context([source], [target], [state]), [mapping()])
    assert plan.operations == ()
    assert plan.decisions == ()


def test_source_only_change_updates_linked_target():
    source = ann("SOURCEANN", "SOURCE01", comment="source updated", relations={PRED_TARGET: ["zotero://select/library/items/TARGETANN"]}, fingerprint="source-new")
    target = ann("TARGETANN", "TARGET01", relations={PRED_SOURCE: ["zotero://select/library/items/SOURCEANN"]}, fingerprint="target-same")
    state = MappingState("SOURCEANN", "TARGETANN", "source-old", "target-same")
    plan = build_plan(context([source], [target], [state]), [mapping()])
    assert [operation.type for operation in plan.operations] == ["update_annotation"]
    assert plan.operations[0].expected_fingerprint == "target-same"


def test_concurrent_source_and_target_edits_require_decision():
    source = ann("SOURCEANN", "SOURCE01", comment="source updated", relations={PRED_TARGET: ["zotero://select/library/items/TARGETANN"]}, fingerprint="source-new")
    target = ann("TARGETANN", "TARGET01", comment="target edited", relations={PRED_SOURCE: ["zotero://select/library/items/SOURCEANN"]}, fingerprint="target-new")
    state = MappingState("SOURCEANN", "TARGETANN", "source-old", "target-old")
    plan = build_plan(context([source], [target], [state]), [mapping()])
    assert plan.operations == ()
    assert plan.decisions[0].kind == "concurrent_edit"


def test_source_deletion_requires_confirmation_before_target_delete():
    target = ann("TARGETANN", "TARGET01", relations={PRED_SOURCE: ["zotero://select/library/items/SOURCEANN"]})
    state = MappingState("SOURCEANN", "TARGETANN", "source-old", target.fingerprint)
    plan = build_plan(context([], [target], [state]), [])
    assert plan.operations == ()
    assert plan.decisions[0].kind == "source_deleted"


def test_unlinked_manual_overlap_requests_link_or_duplicate_decision():
    source = ann("SOURCEANN", "SOURCE01")
    manual = ann("MANUAL01", "TARGET01")
    plan = build_plan(context([source], [manual]), [mapping()])
    assert plan.operations == ()
    assert plan.decisions[0].kind == "existing_target_overlap"
    assert "link_existing" in plan.decisions[0].choices
    assert "create_separate" in plan.decisions[0].choices


def test_mono_dual_overlap_is_distinguished_from_manual_overlap():
    source = ann("SOURCEANN", "SOURCE01")
    existing = ann("TARGETANN", "TARGET01", relations={PRED_SOURCE: ["zotero://select/library/items/OTHERTRANSLATED"]})
    plan = build_plan(context([source], [existing]), [mapping()])
    assert plan.decisions[0].kind == "translated_source_overlap"


def test_low_confidence_mapping_and_read_only_library_never_write():
    source = ann("SOURCEANN", "SOURCE01")
    uncertain = MappingResult("SOURCEANN", "needs_confirmation", (candidate(), candidate("Alternative", [72, 650, 160, 662])), ("ambiguous",))
    plan = build_plan(context([source]), [uncertain])
    assert plan.operations == ()
    assert plan.decisions[0].kind == "ambiguous_mapping"

    readonly = build_plan(context([source], writable=False), [mapping()])
    assert readonly.operations == ()
    assert readonly.status == "blocked"
    assert readonly.blocked[0]["code"] == "library_read_only"


def test_blocked_mapping_is_reported_at_item_scope():
    source = ann("SOURCEANN", "SOURCE01")
    plan = build_plan(context([source]), [mapping(status="blocked")])
    assert plan.status == "needs_confirmation"
    assert plan.decisions[0].kind == "blocked_annotation"
    assert plan.decisions[0].source_key == "SOURCEANN"
    assert plan.decisions[0].choices == ("skip", "cancel")
