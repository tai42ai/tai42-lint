"""The action's entry: checks a consumer against this release, then runs the lints of one run, each to its end."""

from __future__ import annotations

import argparse
import os
import shlex
import subprocess
import sys
from pathlib import Path

from release_check import (
    REMEDY,
    copy_differences,
    group_differences,
    installed_differences,
    latest_release_differences,
)
from runs import RUNS


def repository_root(folder: Path) -> Path:
    """The root of the repository the folder lies in."""
    return next(parent for parent in (folder, *folder.parents) if (parent / ".git").exists())


def differences(run: str, folder: Path) -> list[str]:
    """What the consumer holds that is not this release's, in what the run reads."""
    repository = repository_root(folder)
    found = copy_differences(repository)
    if run == "python":
        found += group_differences(repository)
    if run == "typescript":
        found += installed_differences(folder)
    return found + latest_release_differences(os.environ["ACTION_REPOSITORY"], os.environ["GITHUB_TOKEN"])


def failed_commands(commands: list[list[str]], folder: Path) -> list[str]:
    """Run every command in the folder; those that failed."""
    failed = []
    for command in commands:
        line = shlex.join(command)
        print(f"$ {line}", flush=True)
        result = subprocess.run(command, cwd=folder, check=False)  # noqa: S603 the arguments are the run's own
        if result.returncode:
            failed.append(line)
    return failed


def main() -> None:
    """Check, then lint; exit 1 naming what differs or what failed."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", choices=RUNS, required=True)
    parser.add_argument("--directory", type=Path, required=True)
    parser.add_argument("--check", choices=("true", "false"), required=True)
    options = parser.parse_args()
    folder = options.directory.resolve()
    commands = RUNS[options.run](folder)
    if options.check == "true" and (found := differences(options.run, folder)):
        sys.exit("\n".join([*found, REMEDY]))
    if failed := failed_commands(commands, folder):
        sys.exit("\n".join(["red:", *failed]))


if __name__ == "__main__":
    main()
