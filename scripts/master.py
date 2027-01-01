"""What one release of this repository gives a consumer: the copied files, the pinned tools, the version."""

from __future__ import annotations

import json
from pathlib import Path

TREE = Path(__file__).resolve().parents[1]

PYTHON_FILES = ("python/ruff.toml", "python/pyrightconfig.json", "scripts/check_import_cycles.py")
SHARED_FILES = ("jscpd.json",)
# The tools an install root holds beside the package, for its scripts and the editor.
INSTALLED_TOOLS = ("eslint", "prettier", "typescript", "knip")

_MANIFEST = json.loads((TREE / "package.json").read_bytes())
PACKAGE: str = _MANIFEST["name"]
VERSION: str = _MANIFEST["version"]
TAG = f"v{VERSION}"
PINS: dict[str, str] = _MANIFEST["dependencies"]


def copied_files(*, python: bool) -> dict[str, bytes]:
    """The files of a consumer's copy, by their name in it; the Python half's too where the consumer has one."""
    paths = (*PYTHON_FILES, *SHARED_FILES) if python else SHARED_FILES
    return {Path(path).name: (TREE / path).read_bytes() for path in paths}


def installed_versions() -> dict[str, str]:
    """The version of each package an install root holds: this one's and the tools'."""
    return {PACKAGE: VERSION, **{tool: PINS[tool] for tool in INSTALLED_TOOLS}}
