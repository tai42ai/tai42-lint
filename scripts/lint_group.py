"""The dependency group `lint`, which pins the Python tools: this repository's and a consumer's one."""

from __future__ import annotations

import re
import sys
import tomllib
from typing import TYPE_CHECKING, Any

from check_import_cycles import tracked_files
from master import TREE

if TYPE_CHECKING:
    from pathlib import Path

PROJECT_FILE = "pyproject.toml"
_ARRAY_START = re.compile(r"^\[dependency-groups\][^\n]*\n(?:(?!\[)[^\n]*\n)*?lint\s*=\s*(?=\[)", re.MULTILINE)


def read_project(folder: Path) -> dict[str, Any]:
    """The folder's `pyproject.toml`."""
    return tomllib.loads((folder / PROJECT_FILE).read_text(encoding="utf-8"))


def pins(folder: Path) -> list[str] | None:
    """The group of the folder's `pyproject.toml`, None where it holds none."""
    return read_project(folder).get("dependency-groups", {}).get("lint")


def group_folder(repository: Path) -> Path:
    """The folder of the one `pyproject.toml` of the repository that holds the group."""
    projects = [repository / file.parent for file in tracked_files(repository) if file.name == PROJECT_FILE]
    holders = [folder for folder in projects if pins(folder) is not None]
    if len(holders) != 1:
        named = ", ".join(str(folder / PROJECT_FILE) for folder in holders) or "none"
        sys.exit(f"{repository}: one {PROJECT_FILE} holds the dependency group `lint`; found: {named}")
    return holders[0]


def array_span(text: str) -> tuple[int, int]:
    """Where the group's array starts and ends in the text of a `pyproject.toml`."""
    start = _ARRAY_START.search(text)
    if start is None:
        sys.exit(f"no `lint = [` stands under [dependency-groups] of the {PROJECT_FILE}")
    end = start.end()
    while True:
        end = text.index("]", end) + 1
        try:
            tomllib.loads(f"lint = {text[start.end() : end]}")
        except tomllib.TOMLDecodeError:
            # This bracket closes no array: it stands in a string, a comment or an inner array.
            continue
        return start.end(), end


def with_released_pins(text: str) -> str:
    """The text of a `pyproject.toml` with its group's array as this repository writes it."""
    released = (TREE / PROJECT_FILE).read_text(encoding="utf-8")
    first, last = array_span(released)
    start, end = array_span(text)
    return text[:start] + released[first:last] + text[end:]
