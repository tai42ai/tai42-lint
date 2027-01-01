import json
import re
import subprocess

import pytest
from consumer import REPOSITORY, repository

CONFIGURATION = json.loads((REPOSITORY / "jscpd.json").read_text())


def test_the_test_patterns_name_the_half_s_extensions():
    source = "import { HALF_EXTENSIONS } from './eslint.js'; console.log(JSON.stringify(HALF_EXTENSIONS));"
    half = subprocess.run(
        ["node", "--input-type=module", "--eval", source], cwd=REPOSITORY, capture_output=True, text=True, check=True
    )
    braces = {
        pattern.split("{")[0]: pattern.split("{")[1].rstrip("}").split(",")
        for pattern in CONFIGURATION["ignore"]
        if "{" in pattern
    }
    assert braces == dict.fromkeys(("**/*.test.", "**/*.spec.", "**/test-*."), json.loads(half.stdout))


def test_a_clone_is_red_and_the_copy_and_tests_are_left_out():
    assert CONFIGURATION["exitCode"] == 1
    assert "astro" in CONFIGURATION["format"]
    assert {"**/.tai42-lint/**", "**/tests/**", "**/e2e/**"} <= set(CONFIGURATION["ignore"])
    assert not [pattern for pattern in CONFIGURATION["ignore"] if re.search(r"test-\*\.\*", pattern)]


NAMES = [f"name_{number}" for number in range(30)]
BRACKETED = ["from lib.things import (", *(f"    {name},  # the (first) form" for name in NAMES), ")"]
IMPORTS = {
    "one line each": [f"from lib.things import {name}" for name in NAMES],
    "indented": ["if TYPE_CHECKING:", *(f"    from lib.things import {name}" for name in NAMES)],
    "in brackets over lines": BRACKETED,
    "in brackets and indented": ["if TYPE_CHECKING:", *(f"    {line}" for line in BRACKETED)],
}


SIGNATURE = [
    "def call(",
    *(f"    {name}: dict[str, int] = field(default=(1, (2, 3)))," for name in NAMES),
    ") -> None:",
]
BODY = [f"    {name} = compute({name}, 1)" for name in NAMES]


def scan(root, lines, other=None):
    texts = {"one": "\n".join(lines), "two": "\n".join(other or lines)}
    files = {name: f"{name} = 1\n{text}\n{name} += 2\n" for name, text in texts.items()}
    return subprocess.run(
        [REPOSITORY / "node_modules/.bin/jscpd", "-c", REPOSITORY / "jscpd.json", "."],
        cwd=repository(root, {f"{name}.py": content for name, content in files.items()}),
        capture_output=True,
        text=True,
        check=False,
    )


@pytest.mark.parametrize("lines", IMPORTS.values(), ids=IMPORTS)
def test_import_lines_are_no_repeated_code(tmp_path, lines):
    result = scan(tmp_path, lines)
    assert result.returncode == 0, result.stdout


def test_code_after_the_imports_is_repeated_code(tmp_path):
    result = scan(tmp_path, [*BRACKETED, *(f"{name} = call({name}, 1)" for name in NAMES)])
    assert result.returncode == 1
    assert "Found 1 clones" in result.stdout


@pytest.mark.parametrize("head", ["def call(", "async def call[T: (int, str), **P]("], ids=["plain", "type parameters"])
def test_a_signature_over_lines_is_no_repeated_code(tmp_path, head):
    signature = [head, *SIGNATURE[1:]]
    result = scan(tmp_path, [*signature, "    return None"], [*signature, "    raise NotImplementedError"])
    assert result.returncode == 0, result.stdout


@pytest.mark.parametrize("signature", [SIGNATURE, ["def call(one, two):"]], ids=["over lines", "on one line"])
def test_a_body_is_repeated_code(tmp_path, signature):
    result = scan(tmp_path, [*signature, *BODY])
    assert result.returncode == 1
    assert "Found 1 clones" in result.stdout
