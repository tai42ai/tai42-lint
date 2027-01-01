"""An install root: a folder with its own lock file, and the packages of its workspace."""

from __future__ import annotations

import json
import subprocess
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from pathlib import Path

MANIFEST = "package.json"
WORKSPACE = "pnpm-workspace.yaml"
# Each package manager by the lock file it writes.
LOCK_FILES = {"pnpm-lock.yaml": "pnpm", "package-lock.json": "npm"}


def package_manager(folder: Path) -> str | None:
    """The package manager whose lock file the folder holds, None where it holds none."""
    return next((manager for lock, manager in LOCK_FILES.items() if (folder / lock).is_file()), None)


def read_manifest(folder: Path) -> dict[str, Any]:
    """The folder's `package.json`."""
    return json.loads((folder / MANIFEST).read_bytes())


def packages(root: Path) -> list[Path]:
    """The folders of the root's packages, the root's own first."""
    if package_manager(root) == "npm":
        patterns = read_manifest(root).get("workspaces", [])
        members = [manifest.parent for pattern in patterns for manifest in root.glob(f"{pattern}/{MANIFEST}")]
    elif (root / WORKSPACE).is_file():
        members = _pnpm_packages(root)
    else:
        members = []
    return [root, *sorted(member for member in members if member != root)]


def _pnpm_packages(root: Path) -> list[Path]:
    listing = subprocess.run(
        ["pnpm", "ls", "-r", "--depth", "-1", "--json"],  # noqa: S607 the pnpm of the calling environment
        cwd=root,
        stdout=subprocess.PIPE,
        text=True,
        check=True,
    )
    return [root / package["path"] for package in json.loads(listing.stdout)]
