"""Writes this release into a consumer's checkout: the copy, the pins and the action's tag, every other byte kept."""

from __future__ import annotations

import re
from pathlib import Path

from check_import_cycles import COPY_FOLDER, tracked_files
from install_root import LOCK_FILES, MANIFEST, WORKSPACE, packages, read_manifest
from lint_group import PROJECT_FILE, group_folder, pins, with_released_pins
from master import PACKAGE, TAG, TREE, copied_files, installed_versions

WORKFLOWS = Path(".github/workflows")
_DEPENDENCIES = re.compile(r'"(?:devDependencies|dependencies)"\s*:\s*\{[^}]*\}')
_CATALOG = re.compile(r"^catalog:[^\n]*(?:\n(?:[ \t#][^\n]*)?)*", re.MULTILINE)


def rewrite(file: Path, content: bytes) -> bool:
    """Write the file where its content differs; whether it did."""
    if file.is_file() and file.read_bytes() == content:
        return False
    file.write_bytes(content)
    return True


def with_dependency(text: str, name: str, version: str) -> str:
    """A `package.json` with its dependency on the package at the version; one a catalog holds stays."""
    line = re.compile(rf'("{re.escape(name)}"\s*:\s*")(?!catalog:)[^"]*')
    return _DEPENDENCIES.sub(lambda block: line.sub(rf"\g<1>{version}", block[0]), text)


def with_catalog_entry(text: str, name: str, version: str) -> str:
    """A `pnpm-workspace.yaml` with its catalog's entry of the package at the version."""
    line = re.compile(rf"^([ \t]+(['\"]?){re.escape(name)}\2:[ \t]*['\"]?)[^\s'\"#]+", re.MULTILINE)
    return _CATALOG.sub(lambda block: line.sub(rf"\g<1>{version}", block[0]), text)


def with_action_tag(text: str, action_repository: str) -> str:
    """A workflow with every call of the action at this release's tag."""
    call = re.compile(rf"(uses:\s*['\"]?{re.escape(action_repository)}/\.github/actions/lint@)[^\s'\"#]+")
    return call.sub(rf"\g<1>{TAG}", text)


def install_roots(repository: Path) -> list[Path]:
    """The install roots that take the package."""
    folders = [repository / file.parent for file in tracked_files(repository) if file.name in LOCK_FILES]
    return [folder for folder in folders if PACKAGE in read_manifest(folder).get("devDependencies", {})]


def write_copy(repository: Path) -> list[str]:
    """The copy, whole, for each half it holds a file of; none in a repository that holds no copy."""
    copy = repository / COPY_FOLDER
    if not copy.is_dir():
        return []
    files = copied_files(python=holds_python_half(repository))
    return [f"`{COPY_FOLDER}/{name}`" for name, content in files.items() if rewrite(copy / name, content)]


def holds_python_half(repository: Path) -> bool:
    """Whether the copy is one of a repository with a Python half."""
    return (repository / COPY_FOLDER / "ruff.toml").is_file()


def write_group(folder: Path) -> list[str]:
    """The group `lint` of the folder's `pyproject.toml`."""
    if pins(folder) == pins(TREE):
        return []
    file = folder / PROJECT_FILE
    rewrite(file, with_released_pins(file.read_bytes().decode()).encode())
    return [f"the group `lint`: {', '.join(f'`{pin}`' for pin in pins(TREE) or [])}"]


def write_versions(root: Path) -> list[str]:
    """The package's and the tools' versions in the install root's manifests and catalog."""
    moved = []
    edits = [(folder / MANIFEST, with_dependency) for folder in packages(root)]
    if (root / WORKSPACE).is_file():
        edits.append((root / WORKSPACE, with_catalog_entry))
    for name, version in installed_versions().items():
        for file, edit in edits:
            if rewrite(file, edit(file.read_bytes().decode(), name, version).encode()):
                moved.append(f"`{name}` {version}")
    return moved


def write_action_tag(repository: Path, action_repository: str) -> list[str]:
    """The action's tag in every workflow that calls it."""
    return [
        f"the action's tag in `{file}`"
        for file in tracked_files(repository)
        if file.parent == WORKFLOWS
        and rewrite(
            repository / file,
            with_action_tag((repository / file).read_bytes().decode(), action_repository).encode(),
        )
    ]


def write_empty_changeset(folder: Path) -> None:
    """A changeset that names no package, where the folder's changes each need one."""
    if (folder / ".changeset/config.json").is_file():
        (folder / f".changeset/tai42-lint-{TAG}.md").write_text("---\n---\n", encoding="utf-8")


def write_release(repository: Path, action_repository: str) -> tuple[list[str], list[Path]]:
    """Write everything this release moves in the repository: what moved, and the folders whose locks follow it."""
    roots = install_roots(repository)
    projects = [group_folder(repository)] if holds_python_half(repository) else []
    moved = [
        *write_copy(repository),
        *(line for folder in projects for line in write_group(folder)),
        *(line for root in roots for line in write_versions(root)),
        *write_action_tag(repository, action_repository),
    ]
    folders = list(dict.fromkeys([*projects, *roots]))
    if moved:
        for folder in folders:
            write_empty_changeset(folder)
    return list(dict.fromkeys(moved)), folders
