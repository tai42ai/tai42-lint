import json
import os
import subprocess
import sys

import pytest

from consumer import GROUP, MANIFEST, PYTHON_COPY, REPOSITORY, TYPESCRIPT_COPY, VERSION, Commands, git, repository

BRANCH = "tai42-lint/update"
SUBJECT = f"build(deps): bump tai42-lint to v{VERSION}"
PINS = MANIFEST["dependencies"]
OLD_GROUP = 'lint = [\n    "ruff==0.0.1",  # the [old] one\n    "pyright==0.0.1",\n]'

PROJECT = f"""# A comment that stays.
[project]
name = "app"

[dependency-groups]
dev = [{{ include-group = "lint" }}, "pytest"]
{OLD_GROUP}

[tool.ruff]
extend   =   ".tai42-lint/ruff.toml"
"""
WORKFLOW = """jobs:
  lint:
    steps:
      - uses: actions/checkout@v1
      - uses: acme/lints/.github/actions/lint@v0.0.1
        with: { run: python }
      - uses: 'acme/lints/.github/actions/lint@v0.0.1' # the lints
"""
ROOT = """{
  "name": "web",
  "devDependencies": {
    "@tai42/lint":   "file:../../lints",
    "eslint": "catalog:", "knip": "1.0.0",
    "typescript-eslint": "1.0.0"
  },
  "peerDependencies": { "typescript": ">=1" }
}
"""
MEMBER = '{ "name": "one", "dependencies": { "typescript": "^1.0.0" } }'
CATALOG = """packages:
  - 'packages/*'
catalog:
  # The editor's.
  eslint: ^1.0.0

  'prettier': '1.0.0' # the shape
  eslint-plugin-one: 1.0.0
overrides:
  eslint: 1.0.0
"""
FILES = {
    **PYTHON_COPY,
    ".tai42-lint/ruff.toml": "old\n",
    ".github/workflows/ci.yml": WORKFLOW,
    "pyproject.toml": PROJECT,
    "uv.lock": "old\n",
    "web/package.json": ROOT,
    "web/pnpm-workspace.yaml": CATALOG,
    "web/pnpm-lock.yaml": "old\n",
    "web/.changeset/config.json": "{}",
    "web/packages/one/package.json": MEMBER,
    "other/package.json": '{ "devDependencies": { "typescript": "1.0.0" } }',
    "other/package-lock.json": "old\n",
}
MOVED_ROOT = ROOT.replace("file:../../lints", VERSION).replace('"knip": "1.0.0"', f'"knip": "{PINS["knip"]}"')
MOVED = {
    ".tai42-lint/ruff.toml": PYTHON_COPY[".tai42-lint/ruff.toml"],
    ".github/workflows/ci.yml": WORKFLOW.replace("lint@v0.0.1", f"lint@v{VERSION}"),
    "pyproject.toml": PROJECT.replace(OLD_GROUP, GROUP),
    "uv.lock": "old\nuv lock\n",
    "web/package.json": MOVED_ROOT,
    "web/pnpm-workspace.yaml": CATALOG.replace("eslint: ^1.0.0", f"eslint: {PINS['eslint']}").replace(
        "'prettier': '1.0.0'", f"'prettier': '{PINS['prettier']}'"
    ),
    "web/pnpm-lock.yaml": "old\npnpm install --lockfile-only\n",
    "web/packages/one/package.json": MEMBER.replace("^1.0.0", PINS["typescript"]),
    f"web/.changeset/tai42-lint-v{VERSION}.md": "---\n---\n",
}


class Forge:
    """A server of bare repositories, and stand-ins for the package managers and `gh`."""

    def __init__(self, folder):
        self.folder = folder
        self.tools = Commands(folder / "bin", "gh")
        self.tools.script("uv", 'echo "uv $*" >> uv.lock; ls .. >> "$LISTING"')
        self.tools.script("npm", 'echo "npm $*" >> package-lock.json')
        listing = '[{"path": "\'"$PWD"\'"}, {"path": "\'"$PWD"\'/packages/one"}]'
        self.tools.script("pnpm", f'[ "$1" = ls ] && echo \'{listing}\' || echo "pnpm $*" >> pnpm-lock.yaml')
        self.open_pull_requests("[]")

    def open_pull_requests(self, answer):
        self.tools.script("gh", f"[ \"$2\" = list ] && echo '{answer}' || true")

    def serve(self, name, files):
        source = repository(self.folder / "sources" / name, files)
        git(source, "commit", "--quiet", "--message", "first")
        git(self.folder, "clone", "--quiet", "--bare", str(source), str(self.folder / f"acme/{name}.git"))
        return self.folder / f"acme/{name}.git"

    def update(self, name):
        identity = {f"GIT_{who}_{what}": "bot" for who in ("AUTHOR", "COMMITTER") for what in ("NAME", "EMAIL")}
        return subprocess.run(
            [sys.executable, REPOSITORY / "scripts/update_consumer.py", name],
            env={
                **os.environ,
                **identity,
                "PATH": self.tools.path,
                "LISTING": str(self.folder / "beside"),
                "GITHUB_REPOSITORY": "acme/lints",
                "GITHUB_SERVER_URL": f"file://{self.folder}",
            },
            capture_output=True,
            text=True,
            check=False,
        )

    def pull_request_calls(self):
        return [call for call in self.tools.calls() if call.startswith("gh") and " list " not in call]


@pytest.fixture
def forge(tmp_path):
    return Forge(tmp_path)


def test_the_update_moves_every_pin_and_no_other_byte(forge):
    served = forge.serve("app", FILES)
    result = forge.update("app")
    assert result.returncode == 0, result.stderr
    changed = git(served, "diff", "--name-only", "main", BRANCH).splitlines()
    assert {name: git(served, "show", f"{BRANCH}:{name}") for name in changed} == MOVED
    assert git(served, "log", "--format=%s", f"main..{BRANCH}").splitlines() == [SUBJECT]
    (call,) = forge.pull_request_calls()
    assert call.startswith(f"gh pr create --repo acme/app --head {BRANCH} --title {SUBJECT} --body ")
    body = forge.tools.log.read_text()
    for moved in (
        ".tai42-lint/ruff.toml",
        "ruff==",
        f"`@tai42/lint` {VERSION}",
        "`eslint`",
        ".github/workflows/ci.yml",
    ):
        assert moved in body


def test_line_endings_stay(forge):
    served = forge.serve("app", {**FILES, "pyproject.toml": PROJECT.replace("\n", "\r\n")})
    assert forge.update("app").returncode == 0
    shown = subprocess.run(["git", "show", f"{BRANCH}:pyproject.toml"], cwd=served, capture_output=True, check=True)
    assert shown.stdout.decode() == PROJECT.replace(OLD_GROUP, GROUP).replace("\n", "\r\n")


def test_the_update_gives_a_typescript_consumer_no_python_file(forge):
    files = {
        ".tai42-lint/jscpd.json": "{}",
        "package.json": json.dumps({"devDependencies": {"@tai42/lint": "0.0.1"}}),
        "package-lock.json": "old\n",
    }
    served = forge.serve("site", files)
    assert forge.update("site").returncode == 0
    assert git(served, "ls-tree", "-r", "--name-only", BRANCH).splitlines() == sorted(files)
    assert git(served, "show", f"{BRANCH}:.tai42-lint/jscpd.json") == TYPESCRIPT_COPY[".tai42-lint/jscpd.json"]
    assert git(served, "show", f"{BRANCH}:package-lock.json") == "old\nnpm install --package-lock-only\n"


def test_a_release_s_new_file_of_the_half_arrives(forge):
    files = {name: text for name, text in FILES.items() if name != ".tai42-lint/check_import_cycles.py"}
    served = forge.serve("app", files)
    assert forge.update("app").returncode == 0
    name = ".tai42-lint/check_import_cycles.py"
    assert git(served, "show", f"{BRANCH}:{name}") == PYTHON_COPY[name]


def test_the_update_commits_on_top_of_its_branch_and_rewrites_the_open_pull_request(forge):
    served = forge.serve("app", FILES)
    work = forge.folder / "person"
    git(forge.folder, "clone", "--quiet", str(served), str(work))
    git(work, "switch", "--quiet", "--create", BRANCH)
    (work / "fix.py").write_text("")
    git(work, "add", "--all")
    git(work, "commit", "--quiet", "--message", "a person's fix")
    git(work, "push", "--quiet", "origin", BRANCH)
    forge.open_pull_requests('[{"number": 7}]')
    result = forge.update("app")
    assert result.returncode == 0, result.stderr
    assert git(served, "log", "--format=%s", f"main..{BRANCH}").splitlines() == [SUBJECT, "a person's fix"]
    (call,) = forge.pull_request_calls()
    assert call.startswith(f"gh api --method PATCH repos/acme/app/pulls/7 -f title={SUBJECT} -f body=")


@pytest.mark.parametrize("failing", ["list", "create"])
def test_a_second_run_opens_the_pull_request_the_first_could_not(forge, failing):
    served = forge.serve("app", FILES)
    forge.tools.script("gh", f"[ \"$2\" = {failing} ] && exit 1; echo '[]'")
    assert forge.update("app").returncode == 1
    pushed = git(served, "rev-parse", BRANCH)
    forge.open_pull_requests("[]")
    forge.tools.log.write_text("")
    result = forge.update("app")
    assert result.returncode == 0, result.stderr
    assert git(served, "rev-parse", BRANCH) == pushed
    body = forge.tools.log.read_text()
    assert f"gh pr create --repo acme/app --head {BRANCH} --title {SUBJECT} --body " in body
    assert "- `.tai42-lint/ruff.toml`" in body
    assert "- the group `lint`: " in body


def test_a_catalog_s_last_line_without_a_newline_moves(forge):
    served = forge.serve("app", {**FILES, "web/pnpm-workspace.yaml": "catalog:\n  eslint: 1.0.0\n  knip: 1.0.0"})
    assert forge.update("app").returncode == 0
    moved = f"catalog:\n  eslint: {PINS['eslint']}\n  knip: {PINS['knip']}"
    assert git(served, "show", f"{BRANCH}:web/pnpm-workspace.yaml") == moved


def test_the_packages_of_an_install_root_are_listed_once(forge):
    forge.serve("app", FILES)
    assert forge.update("app").returncode == 0
    assert len([call for call in forge.tools.calls() if call.startswith("pnpm ls")]) == 1


def test_where_nothing_moved_there_is_no_commit_and_no_pull_request(forge):
    served = forge.serve("app", {**FILES, **MOVED})
    result = forge.update("app")
    assert result.returncode == 0, result.stderr
    assert git(served, "branch", "--format=%(refname:short)").splitlines() == ["main"]
    assert [call for call in forge.tools.calls() if not call.startswith("pnpm ls")] == []


def test_a_repository_that_took_neither_half_is_left_as_it_is(forge):
    files = {
        "pyproject.toml": '[project]\nname = "app"\n',
        "uv.lock": "old\n",
        "package.json": json.dumps({"devDependencies": {"eslint": "0.0.1"}}),
        "package-lock.json": "old\n",
        ".github/workflows/ci.yml": "jobs: { test: { steps: [{ uses: actions/checkout@v1 }] } }\n",
    }
    served = forge.serve("app", files)
    result = forge.update("app")
    assert (result.returncode, result.stdout) == (0, f"app: nothing to move to v{VERSION}\n"), result.stderr
    assert git(served, "branch", "--format=%(refname:short)").splitlines() == ["main"]
    assert forge.tools.calls() == []


def test_the_repositories_of_path_sources_stand_beside_the_consumer_for_its_lock(forge):
    sources = (
        "\n[tool.uv.sources]\n"
        'kit = { path = "../kit/core/kit", editable = true }\n'
        'cli = { path = "../kit/core/cli" }\n'
        'own = { path = "packages/own" }\n'
        'far = { git = "https://example.com/far" }\n'
    )
    forge.serve("kit", {"core/kit/pyproject.toml": ""})
    forge.serve("app", {**FILES, "pyproject.toml": PROJECT + sources})
    result = forge.update("app")
    assert result.returncode == 0, result.stderr
    assert (forge.folder / "beside").read_text().split() == ["app", "kit"]


def test_a_failing_command_fails_the_update_naming_the_consumer(forge):
    served = forge.serve("app", FILES)
    forge.tools.script("uv", "echo the cause; exit 2")
    result = forge.update("app")
    assert result.returncode == 1
    *_, cause, failure = result.stderr.splitlines()
    assert cause == "the cause"
    assert failure.startswith("app: the update failed: ")
    assert git(served, "branch", "--format=%(refname:short)").splitlines() == ["main"]
