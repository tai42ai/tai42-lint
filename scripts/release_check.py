"""The check: what a consumer holds of this repository is this release's, and this release is the latest."""

from __future__ import annotations

import json
import urllib.request
from itertools import zip_longest
from typing import TYPE_CHECKING

from check_import_cycles import COPY_FOLDER, python_files
from install_root import MANIFEST, read_manifest
from lint_group import PROJECT_FILE, array_span, group_folder, pins
from master import TAG, TREE, copied_files, installed_versions

if TYPE_CHECKING:
    from pathlib import Path

REMEDY = (
    "What the repository took from the shared lints, the update's pull request moves: merge it, or run the update "
    "where none is open. What it has not taken yet is added as the shared lints' README says. "
    f"The copy, {COPY_FOLDER}/, is never edited by hand."
)


def first_difference(held: bytes, released: bytes) -> int:
    """The number of the first line that differs between two files that do."""
    lines = zip_longest(held.splitlines(keepends=True), released.splitlines(keepends=True))
    return next(number for number, (one, other) in enumerate(lines, 1) if one != other)


def copy_differences(repository: Path) -> list[str]:
    """Each file of the copy that is not the release's, with the first line that differs."""
    found = []
    for name, released in copied_files(python=bool(python_files(repository))).items():
        file = repository / COPY_FOLDER / name
        if not file.is_file():
            found.append(f"{file}: missing")
        elif (held := file.read_bytes()) != released:
            found.append(f"{file}:{first_difference(held, released)}: not the file of {TAG}")
    return found


def group_differences(repository: Path) -> list[str]:
    """The repository's group `lint` where it is not the release's."""
    folder = group_folder(repository)
    held, released = pins(folder), pins(TREE)
    if held == released:
        return []
    file = folder / PROJECT_FILE
    text = file.read_text(encoding="utf-8")
    line = text[: array_span(text)[0]].count("\n") + 1
    return [f"{file}:{line}: the group `lint` is {held}, {TAG}'s is {released}"]


def installed_differences(root: Path) -> list[str]:
    """Each package whose version installed at the install root is not the release's."""
    found = []
    for name, released in installed_versions().items():
        folder = root / "node_modules" / name
        if not (folder / MANIFEST).is_file():
            found.append(f"{folder / MANIFEST}: missing, {TAG} holds {name} {released}")
        elif (held := read_manifest(folder)["version"]) != released:
            lines = (folder / MANIFEST).read_text(encoding="utf-8").splitlines()
            line = next(number for number, text in enumerate(lines, 1) if '"version"' in text)
            found.append(f"{folder / MANIFEST}:{line}: {name} is {held}, {TAG}'s is {released}")
    return found


def latest_release_differences(action_repository: str, token: str) -> list[str]:
    """This release where it is not the action repository's latest."""
    with urllib.request.urlopen(
        urllib.request.Request(
            f"https://api.github.com/repos/{action_repository}/releases/latest",
            headers={"Authorization": f"Bearer {token}"},
        )
    ) as answer:
        latest = json.load(answer)["tag_name"]
    return [] if latest == TAG else [f"the copy is not the latest release's: it is {TAG}'s, the latest is {latest}"]
