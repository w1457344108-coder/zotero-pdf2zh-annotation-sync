import json
from pathlib import Path
from zipfile import ZipFile
import sys

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts"))

from build_xpi import build_xpi


def test_xpi_contains_root_manifest_and_bootstrap(tmp_path):
    output = build_xpi(tmp_path / "plugin.xpi")
    with ZipFile(output) as archive:
        assert "manifest.json" in archive.namelist()
        assert "bootstrap.js" in archive.namelist()
        assert "src/runtime.js" in archive.namelist()
        assert not any("tests/" in name for name in archive.namelist())


def test_xpi_is_deterministic(tmp_path):
    first = build_xpi(tmp_path / "first.xpi")
    second = build_xpi(tmp_path / "second.xpi")
    assert first.read_bytes() == second.read_bytes()


def test_xpi_declares_required_zotero_update_url(tmp_path):
    output = build_xpi(tmp_path / "plugin.xpi")
    with ZipFile(output) as archive:
        manifest = json.loads(archive.read("manifest.json"))

    assert manifest["applications"]["zotero"]["update_url"] == (
        "https://pdf2zh-annotation-sync.invalid/update.json"
    )
