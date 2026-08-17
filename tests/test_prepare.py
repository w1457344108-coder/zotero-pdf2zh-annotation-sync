import pytest

from fixtures.build_pdfs import build_pdf_fixture_set
from pdf2zh_sync.prepare import parse_snapshot, prepare_sync


def snapshot_payload(source_path, target_path, *, dual=True):
    source_width = 1190.56 if dual else 595.28
    return {
        "protocolVersion": 1,
        "writable": True,
        "source": {
            "key": "SOURCE01",
            "parentKey": "PARENT01",
            "libraryID": 1,
            "version": 1,
            "title": "Paper-dual" if dual else "Paper-mono",
            "contentType": "application/pdf",
            "filePath": str(source_path),
            "annotations": [
                {
                    "key": "SOURCEANN",
                    "version": 1,
                    "type": "highlight",
                    "text": "该系统使用三个表格智能体。",
                    "comment": "中文笔记",
                    "color": "#ffd400",
                    "pageLabel": "1",
                    "position": {"pageIndex": 0, "rects": [[70, 725, 300, 741]]},
                    "tags": [{"tag": "重要", "type": 0}],
                    "relations": {},
                    "fingerprint": "source-ann-fp",
                }
            ],
        },
        "target": {
            "key": "TARGET01",
            "parentKey": "PARENT01",
            "libraryID": 1,
            "version": 1,
            "title": "Full Text PDF",
            "contentType": "application/pdf",
            "filePath": str(target_path),
            "annotations": [],
        },
        "notes": [],
    }


def test_parse_snapshot_normalizes_zotero_annotation_json(tmp_path):
    payload = snapshot_payload(tmp_path / "source.pdf", tmp_path / "target.pdf")
    context = parse_snapshot(payload)
    annotation = context.source_annotations[0]
    assert annotation.annotation_type == "highlight"
    assert annotation.tags == ("重要",)
    assert context.target.writable
    assert context.snapshot_fingerprint


def test_prepare_dual_annotation_produces_ready_create_plan(tmp_path):
    fixtures = build_pdf_fixture_set(tmp_path)
    context = parse_snapshot(snapshot_payload(fixtures.dual, fixtures.english, dual=True))
    plan = prepare_sync(context)
    assert plan.status == "ready"
    assert [operation.type for operation in plan.operations] == ["create_annotation"]
    assert plan.evidence["identityVerified"] is True
    assert plan.evidence["sourcePDFSHA256"]
    assert plan.operations[0].payload["annotation"]["text"] == "The system uses three table agents."


def test_prepare_mono_routes_semantic_range_to_confirmation(tmp_path):
    fixtures = build_pdf_fixture_set(tmp_path)
    context = parse_snapshot(snapshot_payload(fixtures.mono, fixtures.english, dual=False))
    plan = prepare_sync(context)
    assert plan.status == "needs_confirmation"
    assert plan.decisions[0].kind == "ambiguous_mapping"


def test_parse_snapshot_rejects_cross_parent_and_wrong_protocol(tmp_path):
    payload = snapshot_payload(tmp_path / "source.pdf", tmp_path / "target.pdf")
    payload["target"]["parentKey"] = "OTHER"
    with pytest.raises(ValueError, match="same parent"):
        parse_snapshot(payload)
    payload["protocolVersion"] = 2
    with pytest.raises(ValueError, match="protocol"):
        parse_snapshot(payload)
