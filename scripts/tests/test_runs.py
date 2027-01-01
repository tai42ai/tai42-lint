import json
import shutil
import subprocess
import sys

import pytest

from consumer import (
    MANIFEST,
    PROJECT,
    REPOSITORY,
    SCRIPTS,
    Commands,
    git,
    lint,
    python_consumer,
    repository,
    typescript_consumer,
)

LAYERS = """
[tool.importlinter]
root_packages = ["upper", "lower"]

[[tool.importlinter.contracts]]
name = "layers"
type = "layers"
layers = ["upper", "lower"]
"""
UNUSED = """
[tool.vulture]
paths = ["source.py", "doubles", "generated", "scripts", "tests"]
exclude = ["generated"]
"""
SUPPORT = """
[tool.tai42-lint]
test-support = ["doubles/*", "*_double.py"]
"""
LOCKED_TOOLS = {"UV_PROJECT_ENVIRONMENT": str(REPOSITORY / ".venv")}
TEST_PATTERNS = (
    "tests/*",
    "*/tests/*",
    "test_*.py",
    "*/test_*.py",
    "*_test.py",
    "*/*_test.py",
    "conftest.py",
    "*/conftest.py",
)


@pytest.fixture
def tools(tmp_path):
    return Commands(tmp_path / "bin", "uv", "npx", "npm")


def test_a_python_run_without_tables_runs_ruff_and_pyright(tmp_path, tools):
    assert lint("python", python_consumer(tmp_path / "app"), path=tools.path).returncode == 0
    assert tools.calls() == [
        "uv run --no-sync ruff check .",
        "uv run --no-sync ruff format --check .",
        "uv run --no-sync pyright",
    ]


@pytest.mark.parametrize(
    ("table", "support"), [("", ()), (SUPPORT, ("doubles/*", "*_double.py"))], ids=["no test support", "test support"]
)
def test_a_python_run_runs_the_layers_and_both_scans_where_their_tables_stand(tmp_path, tools, table, support):
    root = python_consumer(tmp_path / "app", {"pyproject.toml": PROJECT + LAYERS + UNUSED + table})
    assert lint("python", root, path=tools.path).returncode == 0
    patterns = ",".join(f"{root}/{pattern}" for pattern in (*TEST_PATTERNS, *support))
    assert tools.calls()[3:] == [
        "uv run --no-sync lint-imports",
        f"uv run --no-sync vulture --exclude generated,{patterns}",
        "uv run --no-sync vulture",
    ]


def test_every_lint_runs_to_its_end_and_a_red_one_makes_the_run_red(tmp_path, tools):
    tools.script("uv", 'case "$*" in *"ruff check"*) exit 1;; esac')
    result = lint("python", python_consumer(tmp_path / "app"), path=tools.path)
    assert result.returncode == 1
    assert result.stderr.splitlines() == ["red:", "uv run --no-sync ruff check ."]
    assert len(tools.calls()) == 3


def test_the_scans_read_what_the_table_and_the_test_patterns_say(tmp_path):
    def unused(name):
        return f'"""Module."""\n\n\ndef {name}() -> None:\n    """Nothing calls it."""\n'

    root = python_consumer(
        tmp_path / "app",
        {
            "pyproject.toml": PROJECT.replace("app.py", "source.py") + UNUSED + SUPPORT,
            "source.py": unused("in_source"),
            "doubles/store.py": unused("in_support"),
            "scripts/clock_double.py": unused("in_double"),
            "generated/stub.py": unused("in_generated"),
            "scripts/tool.py": unused("in_script"),
            "scripts/test_tool.py": unused("in_script_test"),
            "tests/helper.py": unused("in_tests"),
        },
    )
    result = lint("python", root, environment=LOCKED_TOOLS)
    first, second = result.stdout.split("$ uv run --no-sync vulture")[1:]
    named = ("in_source", "in_generated", "in_script'", "in_script_test", "in_tests", "in_support", "in_double")
    assert [name for name in named if name in first] == ["in_source", "in_script'"]
    assert [name for name in named if name in second] == [name for name in named if name != "in_generated"]
    assert result.returncode == 1


@pytest.mark.parametrize(("lower", "code"), [("", 0), ("import upper\n", 1)], ids=["kept", "broken"])
def test_the_layers_contract_decides_the_run(tmp_path, lower, code):
    root = python_consumer(
        tmp_path / "app",
        {
            "pyproject.toml": PROJECT + LAYERS,
            "upper/__init__.py": '"""Upper."""\n',
            "lower/__init__.py": f'"""Lower."""\n{lower and chr(10) + lower}',
        },
    )
    result = lint("python", root, environment={**LOCKED_TOOLS, "PYTHONPATH": str(root)})
    assert [line for line in result.stderr.splitlines() if "lint-imports" in line] == (
        ["uv run --no-sync lint-imports"] if code else []
    )


@pytest.mark.parametrize(
    "files", [{"README.md": ""}, {"pyproject.toml": "[tool.pyright]\n"}], ids=["no file", "no table"]
)
def test_a_python_run_refuses_a_folder_that_is_no_python_project(tmp_path, tools, files):
    root = repository(tmp_path / "app", files)
    result = lint("python", root, path=tools.path)
    assert result.returncode == 1
    assert str(root) in result.stderr
    assert tools.calls() == []


WORKSPACE = {"pnpm-workspace.yaml": "packages:\n  - 'packages/*'\n"}


def test_a_typescript_run_runs_the_five_scripts_of_the_root_each_to_its_end(tmp_path):
    scripts = {name: f"echo ran-{name.replace(':', '-')}" for name in SCRIPTS} | {"lint": "echo ran-lint && exit 1"}
    manifest = json.dumps({"name": "app", "packageManager": MANIFEST["packageManager"], "scripts": scripts})
    member = json.dumps({"name": "one", "scripts": {"typecheck": "true", "lint": "true"}})
    files = {**WORKSPACE, "package.json": manifest, "packages/one/package.json": member}
    result = lint("typescript", typescript_consumer(tmp_path / "app", files))
    assert [line for line in result.stdout.splitlines() if line.startswith("ran-")] == [
        "ran-typecheck",
        "ran-lint",
        "ran-format-check",
        "ran-knip",
        "ran-knip-production",
    ]
    assert result.stderr.splitlines()[-2:] == ["red:", "pnpm run lint"]


@pytest.mark.parametrize("missing", SCRIPTS)
def test_a_root_without_a_script_is_refused(tmp_path, missing):
    scripts = {name: "true" for name in SCRIPTS if name != missing}
    manifest = json.dumps({"name": "app", "packageManager": MANIFEST["packageManager"], "scripts": scripts})
    root = typescript_consumer(tmp_path / "app", {"package.json": manifest})
    result = lint("typescript", root)
    assert (result.returncode, result.stdout) == (1, "")
    assert result.stderr.strip() == f"{root / 'package.json'}: no script `{missing}`"


@pytest.mark.parametrize("missing", ["typecheck", "lint"])
def test_a_workspace_package_without_a_script_is_refused(tmp_path, missing):
    member = json.dumps({"name": "one", "scripts": {name: "true" for name in ("typecheck", "lint") if name != missing}})
    root = typescript_consumer(tmp_path / "app", {**WORKSPACE, "packages/one/package.json": member})
    result = lint("typescript", root)
    assert (result.returncode, result.stdout) == (1, "")
    assert result.stderr.strip() == f"{root / 'packages/one/package.json'}: no script `{missing}`"


def npm_consumer(root, member_scripts):
    repository(
        root,
        {
            "package.json": json.dumps({"name": "app", "workspaces": ["packages/*"], "scripts": SCRIPTS}),
            "package-lock.json": "{}",
            "packages/one/package.json": json.dumps({"name": "one", "scripts": member_scripts}),
        },
    )
    return root


def test_an_npm_root_runs_by_npm(tmp_path, tools):
    root = npm_consumer(tmp_path / "app", {"typecheck": "true", "lint": "true"})
    assert lint("typescript", root, path=tools.path).returncode == 0
    assert tools.calls() == [f"npm run {script}" for script in SCRIPTS]


def test_an_npm_workspace_package_without_a_script_is_refused(tmp_path, tools):
    root = npm_consumer(tmp_path / "app", {"lint": "true"})
    result = lint("typescript", root, path=tools.path)
    assert result.returncode == 1
    assert f"{root / 'packages/one/package.json'}: no script `typecheck`" in result.stderr
    assert tools.calls() == []


def test_a_typescript_run_refuses_a_folder_without_a_lock_file(tmp_path):
    root = repository(tmp_path / "app", {"package.json": json.dumps({"scripts": SCRIPTS})})
    result = lint("typescript", root)
    assert result.returncode == 1
    assert str(root) in result.stderr


def repeated_code(tree):
    return f"npx --yes --prefix {tree}/scripts jscpd@{MANIFEST['dependencies']['jscpd']} -c {tree}/jscpd.json ."


def test_a_repo_run_starts_jscpd_from_an_installed_checkout(tmp_path):
    assert (REPOSITORY / "node_modules/jscpd").exists()
    result = lint("repo", python_consumer(tmp_path / "app"))
    assert result.returncode == 0, result.stderr
    assert "Found 0 clones" in result.stdout


def test_a_repo_run_reads_circles_only_where_there_is_a_python_half(tmp_path, tools):
    both = lint("repo", python_consumer(tmp_path / "python"), path=tools.path)
    assert f"$ {sys.executable} {REPOSITORY}/scripts/check_import_cycles.py" in both.stdout
    one = lint("repo", typescript_consumer(tmp_path / "typescript"), path=tools.path)
    assert "check_import_cycles" not in one.stdout
    assert tools.calls() == [repeated_code(REPOSITORY)] * 2


def test_a_circle_makes_the_repo_run_red(tmp_path, tools):
    root = python_consumer(tmp_path / "app", {"a.py": "import b\n", "b.py": "import a\n"})
    result = lint("repo", root, path=tools.path)
    assert result.returncode == 1
    assert "2 files reach one another" in result.stdout
    assert tools.calls()


def test_a_repo_run_refuses_a_folder_that_is_no_repository_root(tmp_path, tools):
    root = python_consumer(tmp_path / "app", {"member/app.py": ""})
    result = lint("repo", root / "member", path=tools.path)
    assert result.returncode == 1
    assert str(root / "member") in result.stderr
    assert tools.calls() == []


def tracked_tree(folder):
    """The files of this repository alone, as a runner holds the action's."""
    for name in git(REPOSITORY, "ls-files", "--cached", "--others", "--exclude-standard").splitlines():
        target = folder / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(REPOSITORY / name, target)
    return folder


REPEATED = "\n".join(f"export const value{n} = [{n}, '{n}', compute({n}), {{ key: {n} }}];" for n in range(20))


def test_from_the_tracked_files_alone_jscpd_reads_the_repository_and_not_its_copy(tmp_path):
    tree = tracked_tree(tmp_path / "tree")
    clean = {"one.ts": REPEATED, ".tai42-lint/one.ts": REPEATED, "test-one.mts": REPEATED, "e2e/one.ts": REPEATED}
    for name, files, code in (("clean", clean, 0), ("red", {**clean, "two.tsx": REPEATED}, 1)):
        root = typescript_consumer(tmp_path / name, files)
        command = [sys.executable, "-S", tree / "scripts/lint.py", "--run", "repo", "--directory", root]
        result = subprocess.run([*command, "--check", "false"], capture_output=True, text=True, check=False)
        assert f"$ {repeated_code(tree)}" in result.stdout
        assert result.returncode == code, result.stdout + result.stderr


@pytest.mark.parametrize("script", ["lint.py", "update_consumer.py", "check_import_cycles.py"])
def test_every_script_imports_the_standard_library_alone(tmp_path, script):
    tree = tracked_tree(tmp_path / "tree")
    scripts = tree / "scripts"
    load = f"import runpy, sys; sys.path.insert(0, {str(scripts)!r}); runpy.run_path({str(scripts / script)!r})"
    subprocess.run([sys.executable, "-I", "-S", "-c", load], check=True)
