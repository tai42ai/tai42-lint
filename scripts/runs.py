"""The commands of the action's three runs; a folder that is not what a run reads is refused."""

from __future__ import annotations

import sys
from typing import TYPE_CHECKING

from check_import_cycles import python_files
from install_root import MANIFEST, package_manager, packages, read_manifest
from lint_group import PROJECT_FILE, read_project
from master import PINS, TREE

if TYPE_CHECKING:
    from pathlib import Path

PACKAGE_SCRIPTS = ("typecheck", "lint")
ROOT_SCRIPTS = (*PACKAGE_SCRIPTS, "format:check", "knip", "knip:production")
TEST_PATTERNS = ("tests/*", "test_*.py", "*_test.py", "conftest.py")

Command = list[str]


def python_run(project: Path) -> list[Command]:
    """Ruff, Pyright, and the layers and unused code where the project holds their tables.

    Unused code is scanned twice: production, the tests and the declared test support left out, then everything.
    """
    tools = read_project(project).get("tool", {}) if (project / PROJECT_FILE).is_file() else {}
    if "ruff" not in tools:
        sys.exit(f"{project}: no {PROJECT_FILE} with [tool.ruff] stands here")
    commands = [["ruff", "check", "."], ["ruff", "format", "--check", "."], ["pyright"]]
    if "importlinter" in tools:
        commands.append(["lint-imports"])
    if "vulture" in tools:
        # The option replaces the table's own list, so it carries both.
        support = [f"{project}/{pattern}" for pattern in tools.get("tai42-lint", {}).get("test-support", [])]
        excluded = [*tools["vulture"].get("exclude", []), *test_patterns(project), *support]
        commands += [["vulture", "--exclude", ",".join(excluded)], ["vulture"]]
    return [["uv", "run", "--no-sync", *command] for command in commands]


def test_patterns(project: Path) -> list[str]:
    """Vulture's patterns of the project's tests, anchored at it: vulture matches them against absolute paths."""
    return [f"{project}/{depth}{pattern}" for pattern in TEST_PATTERNS for depth in ("", "*/")]


def typescript_run(root: Path) -> list[Command]:
    """The install root's own scripts."""
    manager = package_manager(root)
    if manager is None:
        sys.exit(f"{root}: no lock file of pnpm or npm stands here")
    missing = [
        f"{folder / MANIFEST}: no script `{script}`"
        for folder in packages(root)
        for script in (ROOT_SCRIPTS if folder == root else PACKAGE_SCRIPTS)
        if script not in read_manifest(folder).get("scripts", {})
    ]
    if missing:
        sys.exit("\n".join(missing))
    return [[manager, "run", script] for script in ROOT_SCRIPTS]


def repo_run(repository: Path) -> list[Command]:
    """The circular imports of the Python half, where there is one, and the repeated code."""
    if not (repository / ".git").exists():
        sys.exit(f"{repository}: not the root of a repository")
    circles = [[sys.executable, str(TREE / "scripts" / "check_import_cycles.py")]] if python_files(repository) else []
    config = str(TREE / "jscpd.json")
    # Where the prefix holds node_modules with this jscpd, npx takes that one and puts its bin on no path.
    prefix = str(TREE / "scripts")
    return [*circles, ["npx", "--yes", "--prefix", prefix, f"jscpd@{PINS['jscpd']}", "-c", config, "."]]


RUNS = {"python": python_run, "typescript": typescript_run, "repo": repo_run}
