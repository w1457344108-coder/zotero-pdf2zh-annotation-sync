import pytest

from pdf2zh_sync.models import DecisionRequest, MappingCandidate, Operation, SyncPlan
from pdf2zh_sync.resolve import ResolutionError, resolve_plan


def make_plan():
    candidate = MappingCandidate(0, "English", {"pageIndex": 0, "rects": [[1, 2, 3, 4]]}, 0.8, ("candidate",))
    operation = Operation("create_annotation", None, None, {"annotation": {"type": "highlight"}})
    decision = DecisionRequest(
        "ambiguous_mapping", "SOURCEANN", None, "Choose", (candidate,), ("candidate:0", "skip", "cancel"),
        {"operationTemplates": {"candidate:0": operation.to_dict()}},
    )
    return SyncPlan.new(
        source_key="SOURCE", target_key="TARGET", parent_key="PARENT", snapshot_fingerprint="fp",
        operations=(), decisions=(decision,), blocked=(),
    )


def test_resolve_adds_only_explicitly_selected_operation():
    result = resolve_plan(make_plan(), {"0": "candidate:0"})
    assert result.status == "ready"
    assert result.operations[0].type == "create_annotation"


def test_skip_resolves_without_write_and_missing_choice_remains_pending():
    skipped = resolve_plan(make_plan(), {"ambiguous_mapping:SOURCEANN": "skip"})
    assert skipped.status == "ready"
    assert skipped.operations == ()
    assert resolve_plan(make_plan(), {}).status == "needs_confirmation"


def test_invalid_or_cancelled_choice_is_rejected():
    with pytest.raises(ResolutionError, match="invalid choice"):
        resolve_plan(make_plan(), {"0": "invented"})
    with pytest.raises(ResolutionError, match="cancelled"):
        resolve_plan(make_plan(), {"0": "cancel"})
