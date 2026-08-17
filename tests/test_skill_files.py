from pathlib import Path
import json


SKILL_ROOT = Path(__file__).parents[1] / "skill" / "zotero-pdf2zh-sync"


def test_skill_metadata_and_required_files_exist():
    text = (SKILL_ROOT / "SKILL.md").read_text(encoding="utf-8")
    assert text.startswith("---\nname: zotero-pdf2zh-sync\n")
    assert "同步" in text
    assert "PDF2zh" in text
    for relative in (
        "agents/openai.yaml",
        "references/workflow.md",
        "references/decisions.md",
        "references/troubleshooting.md",
        "scripts/run_sync.ps1",
        "scripts/sync.py",
        "evals/evals.json",
    ):
        assert (SKILL_ROOT / relative).is_file(), relative


def test_skill_requires_prepare_before_commit_and_preserves_safety_gates():
    text = (SKILL_ROOT / "SKILL.md").read_text(encoding="utf-8")
    workflow = text[text.index("## Required workflow") :]
    assert workflow.index("prepare") < workflow.index("commit")
    assert "needs_confirmation" in text
    assert "SQLite" in text
    assert "Never modify or embed annotations into PDF files" in text
    assert "stale plan" in text


def test_evals_cover_write_preview_undo_and_near_miss():
    payload = json.loads((SKILL_ROOT / "evals" / "evals.json").read_text(encoding="utf-8"))
    assert payload["skill_name"] == "zotero-pdf2zh-sync"
    prompts = "\n".join(item["prompt"] for item in payload["evals"])
    assert "dry-run" in prompts
    assert "dual" in prompts
    assert "撤销" in prompts
    assert "翻译" in prompts


def test_runner_uses_bundled_runtime_without_hardcoded_username():
    runner = (SKILL_ROOT / "scripts" / "run_sync.ps1").read_text(encoding="utf-8")
    assert "$env:USERPROFILE" in runner
    assert "C:\\Users\\cloud" not in runner
