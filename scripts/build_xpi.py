"""Build a deterministic bootstrapped Zotero XPI from the plugin directory."""

from __future__ import annotations

import json
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo


PROJECT_DIR = Path(__file__).resolve().parents[1]
PLUGIN_DIR = PROJECT_DIR / "plugin"
DEFAULT_OUTPUT = PROJECT_DIR / "dist" / "pdf2zh-annotation-sync.xpi"
REQUIRED_FILES = {"manifest.json", "bootstrap.js", "src/constants.js", "src/runtime.js"}


def build_xpi(output: Path = DEFAULT_OUTPUT, plugin_dir: Path = PLUGIN_DIR) -> Path:
    """Validate and package plugin files at the root of a reproducible XPI."""
    output = Path(output)
    validate_plugin(plugin_dir)
    output.parent.mkdir(parents=True, exist_ok=True)
    with ZipFile(output, "w", ZIP_DEFLATED, compresslevel=9) as archive:
        for path in sorted(plugin_dir.rglob("*")):
            if not path.is_file() or "tests" in path.relative_to(plugin_dir).parts:
                continue
            relative = path.relative_to(plugin_dir).as_posix()
            info = ZipInfo(relative, date_time=(1980, 1, 1, 0, 0, 0))
            info.compress_type = ZIP_DEFLATED
            archive.writestr(info, path.read_bytes(), compress_type=ZIP_DEFLATED, compresslevel=9)
    return output


def validate_plugin(plugin_dir: Path) -> None:
    missing = sorted(name for name in REQUIRED_FILES if not (plugin_dir / name).is_file())
    if missing:
        raise ValueError(f"plugin is missing required files: {', '.join(missing)}")
    manifest = json.loads((plugin_dir / "manifest.json").read_text(encoding="utf-8"))
    if manifest.get("browser_specific_settings", {}).get("gecko", {}).get("id") != "pdf2zh-annotation-sync@codex.local":
        raise ValueError("manifest does not declare the PDF2zh add-on id")


if __name__ == "__main__":
    print(build_xpi())
