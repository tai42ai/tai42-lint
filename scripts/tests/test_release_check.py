import json
import re

import pytest

from consumer import (
    GROUP,
    PROJECT,
    PYTHON_COPY,
    VERSION,
    Commands,
    lint,
    python_consumer,
    typescript_consumer,
    write,
)

REMEDY = "the update's pull request moves: merge it, or run the update where none is open"


@pytest.fixture
def tools(tmp_path):
    return Commands(tmp_path / "bin", "uv", "pnpm", "npx")


def refused(result, tools):
    assert result.returncode == 1
    assert REMEDY in result.stderr
    assert "never edited by hand" in result.stderr
    assert tools.calls() == []
    return result.stderr


@pytest.mark.parametrize("run", ["python", "repo"])
def test_a_python_consumer_that_equals_the_release_is_linted(tmp_path, tools, run):
    result = lint(run, python_consumer(tmp_path / "app"), check=True, path=tools.path)
    assert result.returncode == 0, result.stderr
    assert tools.calls()


def test_a_typescript_consumer_that_equals_the_release_is_linted(tmp_path, tools):
    result = lint("typescript", typescript_consumer(tmp_path / "app"), check=True, path=tools.path)
    assert result.returncode == 0, result.stderr
    assert tools.calls()


@pytest.mark.parametrize("name", PYTHON_COPY)
def test_a_copied_file_that_differs_by_one_byte_is_named_with_its_line(tmp_path, tools, name):
    lines = PYTHON_COPY[name].splitlines(keepends=True)
    edited = "".join([*lines[:2], " " + lines[2], *lines[3:]])
    root = python_consumer(tmp_path / "app", {name: edited})
    assert f"{root / name}:3: " in refused(lint("python", root, check=True, path=tools.path), tools)


def test_a_half_not_taken_yet_is_sent_to_the_readme(tmp_path, tools):
    root = typescript_consumer(tmp_path / "app", {"tool.py": ""})
    message = refused(lint("repo", root, check=True, path=tools.path), tools)
    assert f"{root / '.tai42-lint/ruff.toml'}: missing" in message
    assert "What it has not taken yet is added as the shared lints' README says." in message


def test_a_copied_file_cut_short_is_named(tmp_path, tools):
    text = PYTHON_COPY[".tai42-lint/ruff.toml"]
    root = python_consumer(tmp_path / "app", {".tai42-lint/ruff.toml": text.rstrip("\n")})
    last = len(text.splitlines())
    assert f"ruff.toml:{last}: " in refused(lint("python", root, check=True, path=tools.path), tools)


def test_a_missing_file_of_the_copy_is_named(tmp_path, tools):
    root = python_consumer(tmp_path / "app")
    missing = root / ".tai42-lint/ruff.toml"
    missing.unlink()
    assert f"{missing}: missing" in refused(lint("repo", root, check=True, path=tools.path), tools)


@pytest.mark.parametrize(
    "group",
    [GROUP.replace(', "vulture', ', "extra==1", "vulture'), re.sub(r'"vulture==[^"]+", ', "", GROUP)],
    ids=["one pin more", "one pin less"],
)
def test_a_group_that_is_not_the_release_s_is_named(tmp_path, tools, group):
    assert group != GROUP
    root = python_consumer(tmp_path / "app", {"pyproject.toml": PROJECT.replace(GROUP, group)})
    assert f"{root / 'pyproject.toml'}:2: " in refused(lint("python", root, check=True, path=tools.path), tools)


def test_a_member_is_checked_by_the_group_of_its_repository(tmp_path, tools):
    member = '[tool.ruff]\nextend = "../.tai42-lint/ruff.toml"\n'
    root = python_consumer(tmp_path / "app", {"member/pyproject.toml": member})
    assert lint("python", root / "member", check=True, path=tools.path).returncode == 0


@pytest.mark.parametrize(
    ("member", "project"),
    [(f"[dependency-groups]\n{GROUP}\n", PROJECT), ("", PROJECT.replace(GROUP, "").replace('"lint"', '"x"'))],
    ids=["two", "none"],
)
def test_a_repository_without_one_group_is_refused(tmp_path, tools, member, project):
    root = python_consumer(tmp_path / "app", {"pyproject.toml": project, "member/pyproject.toml": member})
    result = lint("python", root, check=True, path=tools.path)
    assert result.returncode == 1
    assert "dependency group `lint`" in result.stderr
    assert tools.calls() == []


@pytest.mark.parametrize("name", ["@tai42/lint", "eslint", "prettier", "typescript", "knip"])
def test_an_installed_version_that_is_not_the_release_s_is_named(tmp_path, tools, name):
    root = typescript_consumer(tmp_path / "app")
    manifest = f"node_modules/{name}/package.json"
    write(root, {manifest: json.dumps({"name": name, "version": "9.9.9"}, indent=2)})
    message = refused(lint("typescript", root, check=True, path=tools.path), tools)
    assert f"{root / manifest}:3: {name} is 9.9.9" in message


def test_a_package_that_is_not_installed_is_named(tmp_path, tools):
    root = typescript_consumer(tmp_path / "app")
    manifest = root / "node_modules/knip/package.json"
    manifest.unlink()
    assert f"{manifest}: missing" in refused(lint("typescript", root, check=True, path=tools.path), tools)


@pytest.mark.parametrize("run", ["python", "repo"])
def test_a_release_that_is_not_the_latest_is_refused(tmp_path, tools, run):
    root = python_consumer(tmp_path / "app")
    message = refused(lint(run, root, check=True, latest="v99.0.0", path=tools.path), tools)
    assert f"the copy is not the latest release's: it is v{VERSION}'s, the latest is v99.0.0" in message


def test_without_the_check_nothing_is_compared(tmp_path, tools):
    root = python_consumer(tmp_path / "app", {".tai42-lint/ruff.toml": "", "pyproject.toml": "[tool.ruff]\n"})
    assert lint("python", root, latest="v99.0.0", path=tools.path).returncode == 0
    assert tools.calls()
