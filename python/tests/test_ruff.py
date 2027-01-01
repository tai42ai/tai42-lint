import json
import subprocess

from consumer import PROJECT, REPOSITORY, python_consumer

TEST_ONLY = "def test_it(unused):\n    print(unused)\n    assert True\n"
SCRIPT = '"""Prints."""\n\nprint("done")\n'
MEMBER = '[tool.ruff]\nextend = "../.tai42-lint/ruff.toml"\n'
FILES = {
    "pyproject.toml": PROJECT.replace("[tool.ruff]\n", '[tool.ruff]\nextend-exclude = ["./member"]\n'),
    "member/pyproject.toml": MEMBER,
    **{
        f"{folder}{name}": text
        for folder in ("", "member/")
        for name, text in {
            "source.py": SCRIPT,
            "tests/helper.py": TEST_ONLY,
            "tests/deep/helper.py": TEST_ONLY,
            "test_source.py": TEST_ONLY,
            "source_test.py": TEST_ONLY,
            "conftest.py": TEST_ONLY,
            "scripts/tool.py": SCRIPT,
            "scripts/deep/tool.py": "print(1)\n",
        }.items()
    },
}


def ruff(folder, *arguments):
    return subprocess.run(
        [REPOSITORY / ".venv/bin/ruff", "check", ".", *arguments],
        cwd=folder,
        capture_output=True,
        text=True,
        check=False,
    ).stdout


def test_the_exemptions_reach_tests_and_scripts_at_the_root_and_in_a_member(tmp_path):
    root = python_consumer(tmp_path, FILES)
    for project in (root, root / "member"):
        found = json.loads(ruff(project, "--output-format", "json"))
        named = {(finding["filename"].removeprefix(f"{project}/"), finding["code"]) for finding in found}
        assert named == {("source.py", "T201"), ("scripts/deep/tool.py", "D100")}


def test_the_copy_is_outside_a_consumer_s_runs(tmp_path):
    root = python_consumer(tmp_path, FILES)
    files = ruff(root, "--show-files")
    assert f"{root}/scripts/tool.py" in files
    assert ".tai42-lint" not in files
    assert f"{root}/member/" not in files


def test_the_circle_script_is_linted_here_as_a_script():
    script = REPOSITORY / "scripts/check_import_cycles.py"
    assert str(script) in ruff(REPOSITORY, "--show-files").splitlines()
    assert "print(" in script.read_text()
