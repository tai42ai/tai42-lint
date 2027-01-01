"""Fixture repositories laid out as a consumer's, and the calls the tests make in them."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

REPOSITORY = Path(__file__).resolve().parents[2]
MANIFEST = json.loads((REPOSITORY / "package.json").read_text())
VERSION = MANIFEST["version"]
GROUP = next(line for line in (REPOSITORY / "pyproject.toml").read_text().splitlines() if line.startswith("lint = "))
SCRIPTS = {"typecheck": "true", "lint": "true", "format:check": "true", "knip": "true", "knip:production": "true"}
PYTHON_COPY = {
    ".tai42-lint/ruff.toml": (REPOSITORY / "python/ruff.toml").read_text(),
    ".tai42-lint/pyrightconfig.json": (REPOSITORY / "python/pyrightconfig.json").read_text(),
    ".tai42-lint/check_import_cycles.py": (REPOSITORY / "scripts/check_import_cycles.py").read_text(),
    ".tai42-lint/jscpd.json": (REPOSITORY / "jscpd.json").read_text(),
}
TYPESCRIPT_COPY = {".tai42-lint/jscpd.json": PYTHON_COPY[".tai42-lint/jscpd.json"]}
PROJECT = f"""[dependency-groups]
{GROUP}
dev = [{{ include-group = "lint" }}]

[tool.ruff]
extend = ".tai42-lint/ruff.toml"

[tool.pyright]
extends = ".tai42-lint/pyrightconfig.json"
include = ["app.py"]
"""
LATEST_RELEASE = """
import io, os, urllib.request

def urlopen(request):
    assert request.full_url == "https://api.github.com/repos/acme/lints/releases/latest"
    assert request.get_header("Authorization") == "Bearer the-token"
    return io.BytesIO(b'{"tag_name": "%s"}' % os.environ["LATEST"].encode())

urllib.request.urlopen = urlopen
"""


def write(root: Path, files: dict[str, str]) -> None:
    """Write each file under the root."""
    for name, text in files.items():
        file = root / name
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(text, newline="")


def git(folder: Path, *arguments: str) -> str:
    """Git's output in the folder."""
    identity = ("-c", "user.name=alice", "-c", "user.email=alice@example.com")
    return subprocess.run(["git", *identity, *arguments], cwd=folder, capture_output=True, text=True, check=True).stdout


def repository(root: Path, files: dict[str, str]) -> Path:
    """A repository that tracks the files."""
    write(root, files)
    git(root, "init", "--quiet", "--initial-branch", "main")
    git(root, "add", "--all")
    return root


def python_consumer(root: Path, files: dict[str, str] | None = None) -> Path:
    """A repository with a Python half that equals the master."""
    return repository(root, {**PYTHON_COPY, "pyproject.toml": PROJECT, "app.py": '"""App."""\n', **(files or {})})


def typescript_consumer(root: Path, files: dict[str, str] | None = None) -> Path:
    """A repository with a TypeScript half, installed, that equals the master."""
    manifest = {"name": "app", "packageManager": MANIFEST["packageManager"], "scripts": SCRIPTS}
    installed = {name: MANIFEST["dependencies"][name] for name in ("eslint", "prettier", "typescript", "knip")}
    for name, version in {"@tai42/lint": VERSION, **installed}.items():
        write(root, {f"node_modules/{name}/package.json": json.dumps({"name": name, "version": version}, indent=2)})
    defaults = {
        ".gitignore": "node_modules/\n",
        "package.json": json.dumps(manifest),
        "pnpm-lock.yaml": "lockfileVersion: '9.0'\n",
    }
    return repository(root, {**TYPESCRIPT_COPY, **defaults, **(files or {})})


class Commands:
    """Stand-ins for the tools, first on PATH, which record every call and succeed or fail as told."""

    def __init__(self, folder: Path, *names: str) -> None:
        """Make a stand-in for each name."""
        self.folder = folder
        self.log = folder / "calls.log"
        folder.mkdir()
        self.log.touch()
        for name in names:
            self.script(name)

    def script(self, name: str, body: str = "") -> None:
        """A stand-in that records its call, then runs the body."""
        file = self.folder / name
        file.write_text(f'#!/bin/sh\nprintf "%s\\n" "{name} $*" >> "{self.log}"\n{body}\n')
        file.chmod(0o755)

    @property
    def path(self) -> str:
        """The PATH that finds the stand-ins first."""
        return f"{self.folder}:{os.environ['PATH']}"

    def calls(self) -> list[str]:
        """Every call made so far."""
        return self.log.read_text().splitlines()


def lint(
    run: str,
    folder: Path,
    *,
    check: bool = False,
    latest: str = f"v{VERSION}",
    path: str = os.environ["PATH"],
    environment: dict[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:
    """Run the action's script on the folder, GitHub answering with the latest release."""
    stand_in = folder.parent / "github"
    write(stand_in, {"sitecustomize.py": LATEST_RELEASE})
    return subprocess.run(
        [
            sys.executable,
            REPOSITORY / "scripts/lint.py",
            "--run",
            run,
            "--directory",
            ".",
            "--check",
            str(check).lower(),
        ],
        cwd=folder,
        env={
            **os.environ,
            "PATH": path,
            "PYTHONPATH": str(stand_in),
            "ACTION_REPOSITORY": "acme/lints",
            "GITHUB_TOKEN": "the-token",
            "LATEST": latest,
            **(environment or {}),
        },
        capture_output=True,
        text=True,
        check=False,
    )
