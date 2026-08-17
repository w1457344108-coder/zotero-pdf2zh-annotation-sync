import json

from fixtures.build_pdfs import build_pdf_fixture_set
from pdf2zh_sync.cli import main, plan_to_plugin_wire
from pdf2zh_sync.models import Operation, SyncPlan
from test_prepare import snapshot_payload


class FakeClient:
    payload = None
    commit_calls = 0

    def __init__(self, **kwargs):
        pass

    def status(self):
        return {"protocolVersion": 1, "zoteroVersion": "9.0.6", "sessionToken": "token"}

    def selection(self):
        return {"protocolVersion": 1, "sourceKey": "SOURCE01", "targetKey": "TARGET01"}

    def snapshot(self, source_key, target_key):
        return self.payload

    def commit(self, plan):
        type(self).commit_calls += 1
        return {"batchId": plan["batchId"], "counts": {"created": 1}}

    def undo(self, **kwargs):
        return {"batchId": "batch", "undone": True, "conflicts": []}


def test_dry_run_emits_plan_without_commit(tmp_path, capsys):
    fixtures = build_pdf_fixture_set(tmp_path)
    FakeClient.payload = snapshot_payload(fixtures.dual, fixtures.english)
    FakeClient.commit_calls = 0
    code = main(["dry-run", "--source-key", "SOURCE01", "--target-key", "TARGET01"], client_factory=FakeClient)
    payload = json.loads(capsys.readouterr().out)
    assert code == 0
    assert payload["status"] == "ready"
    assert FakeClient.commit_calls == 0


def test_prepare_writes_plan_and_resolve_requires_all_decisions(tmp_path, capsys):
    fixtures = build_pdf_fixture_set(tmp_path)
    FakeClient.payload = snapshot_payload(fixtures.mono, fixtures.english, dual=False)
    plan_path = tmp_path / "plan.json"
    code = main(
        ["prepare", "--source-key", "SOURCE01", "--target-key", "TARGET01", "--out", str(plan_path)],
        client_factory=FakeClient,
    )
    capsys.readouterr()
    assert code == 2
    assert json.loads(plan_path.read_text(encoding="utf-8"))["status"] == "needs_confirmation"

    resolved_path = tmp_path / "resolved.json"
    code = main(
        ["resolve", "--plan", str(plan_path), "--choices", '{"0":"candidate:0"}', "--out", str(resolved_path)],
        client_factory=FakeClient,
    )
    capsys.readouterr()
    assert code == 0
    assert json.loads(resolved_path.read_text(encoding="utf-8"))["status"] == "ready"


def test_commit_rejects_unresolved_plan_before_write(tmp_path, capsys):
    operation = Operation("create_annotation", None, None, {"annotation": {"type": "highlight"}, "sourceKey": "A"})
    plan = SyncPlan.new(
        source_key="SOURCE", target_key="TARGET", parent_key="PARENT", snapshot_fingerprint="fp",
        operations=(operation,), decisions=(), blocked=(), evidence={},
    )
    wire = plan_to_plugin_wire(plan)
    assert wire["operations"][0]["type"] == "create_annotation"
    json.dumps(wire)

    blocked = SyncPlan.new(
        source_key="SOURCE", target_key="TARGET", parent_key="PARENT", snapshot_fingerprint="fp",
        operations=(), decisions=(), blocked=({"code": "blocked"},), evidence={},
    )
    path = tmp_path / "blocked.json"
    path.write_text(json.dumps(blocked.to_dict()), encoding="utf-8")
    FakeClient.commit_calls = 0
    assert main(["commit", "--plan", str(path)], client_factory=FakeClient) == 1
    assert FakeClient.commit_calls == 0
    assert "unresolved" in json.loads(capsys.readouterr().out)["error"]


def test_status_and_undo_are_structured(capsys):
    assert main(["status"], client_factory=FakeClient) == 0
    assert json.loads(capsys.readouterr().out)["zoteroVersion"] == "9.0.6"
    assert main(["undo"], client_factory=FakeClient) == 0
    assert json.loads(capsys.readouterr().out)["status"] == "undone"
