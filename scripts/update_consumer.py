"""Opens, in one consumer, the pull request that moves it to this release.

Usage: update_consumer.py <repository name>; the consumer stands beside this repository, under the same owner. Git and
`gh` take their credentials from the calling environment.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from check_import_cycles import tracked_files
from consumer_files import write_release
from install_root import package_manager
from lint_group import PROJECT_FILE, read_project
from master import TAG

BRANCH = "tai42-lint/update"
SUBJECT = f"build(deps): bump tai42-lint to {TAG}"
NODE_LOCKS = {
    "pnpm": ["pnpm", "install", "--lockfile-only"],
    "npm": ["npm", "install", "--package-lock-only"],
}


def call(folder: Path, *command: str) -> str:
    """Run the command in the folder; its output. A failure raises."""
    done = subprocess.run(command, cwd=folder, stdout=subprocess.PIPE, text=True, check=True)  # noqa: S603 the script's own arguments
    return done.stdout


def switch_to_branch(repository: Path) -> bool:
    """Put the checkout on the update's branch; whether the consumer had one, which then replaces what was written."""
    standing = bool(call(repository, "git", "ls-remote", "--heads", "origin", BRANCH))
    if standing:
        call(repository, "git", "stash", "--include-untracked")
        call(repository, "git", "fetch", "--depth", "1", "origin", BRANCH)
        call(repository, "git", "switch", "--create", BRANCH, "FETCH_HEAD")
    else:
        call(repository, "git", "switch", "--create", BRANCH)
    return standing


def siblings(repository: Path) -> set[str]:
    """The repositories beside this one that its projects take packages from by path."""
    names = set()
    for file in tracked_files(repository):
        if file.name != PROJECT_FILE:
            continue
        folder = (repository / file).parent
        sources = read_project(folder).get("tool", {}).get("uv", {}).get("sources", {})
        for source in sources.values():
            if "path" in source:
                target = Path(os.path.normpath(folder / source["path"]))
                if not target.is_relative_to(repository):
                    names.add(target.relative_to(repository.parent).parts[0])
    return names


def lock_again(folder: Path) -> None:
    """Resolve the folder's locks for its new pins, by the managers that wrote them."""
    if (folder / "uv.lock").is_file():
        call(folder, "uv", "lock")
    manager = package_manager(folder)
    if manager:
        call(folder, *NODE_LOCKS[manager])


def push(repository: Path) -> None:
    """Commit the change on top of the update's branch and push it."""
    call(repository, "git", "add", "--all")
    call(repository, "git", "commit", "--message", SUBJECT)
    call(repository, "git", "push", "origin", BRANCH)


def propose(repository: Path, slug: str, moved: list[str]) -> None:
    """Open the branch's pull request, or bring the open one up to this release."""
    body = "\n".join([f"The shared lints move to {TAG}:", "", *(f"- {line}" for line in moved)])
    listing = call(repository, "gh", "pr", "list", "--repo", slug, "--head", BRANCH, "--json", "number")
    numbers = [pull_request["number"] for pull_request in json.loads(listing)]
    if numbers:
        pull_request = f"repos/{slug}/pulls/{numbers[0]}"
        call(repository, "gh", "api", "--method", "PATCH", pull_request, "-f", f"title={SUBJECT}", "-f", f"body={body}")
    else:
        call(repository, "gh", "pr", "create", "--repo", slug, "--head", BRANCH, "--title", SUBJECT, "--body", body)


def update(name: str, action_repository: str, server: str) -> None:
    """Move the consumer to this release; nothing where its default branch holds nothing that moves."""
    owner = action_repository.split("/")[0]
    with tempfile.TemporaryDirectory() as folder:
        work = Path(folder).resolve()
        repository = work / name
        call(work, "git", "clone", "--depth", "1", f"{server}/{owner}/{name}.git", name)
        moved, locked = write_release(repository, action_repository)
        if not moved:
            print(f"{name}: nothing to move to {TAG}")
            return
        pending = moved
        if switch_to_branch(repository):
            pending, locked = write_release(repository, action_repository)
        if pending:
            for sibling in siblings(repository):
                call(work, "git", "clone", "--depth", "1", f"{server}/{owner}/{sibling}.git", sibling)
            for root in locked:
                lock_again(root)
            push(repository)
        propose(repository, f"{owner}/{name}", moved)
        print(f"{name}: moved to {TAG}")


def main() -> None:
    """Update the consumer the command line names."""
    name = sys.argv[1]
    try:
        update(name, os.environ["GITHUB_REPOSITORY"], os.environ["GITHUB_SERVER_URL"])
    except subprocess.CalledProcessError as error:
        # pnpm writes its errors on the output `call` keeps.
        sys.exit(f"{error.stdout or ''}{name}: the update failed: {error}")


if __name__ == "__main__":
    main()
