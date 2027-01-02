import platform
import subprocess
import sys

import pytest

from consumer import REPOSITORY, repository


def circles(root):
    return subprocess.run(
        [sys.executable, REPOSITORY / "scripts/check_import_cycles.py"],
        cwd=root,
        capture_output=True,
        text=True,
        check=False,
    )


FOUND = {
    "an import inside a function": (
        {"a.py": "def f():\n    import b\n", "b.py": "import a\n"},
        ["a.py", "b.py"],
    ),
    "relative imports of a package": (
        {"src/p/__init__.py": "", "src/p/a.py": "from . import b\n", "src/p/b.py": "from .a import x\n"},
        ["src/p/a.py", "src/p/b.py"],
    ),
    "a folder with no __init__.py inside a package": (
        {
            "src/p/__init__.py": "",
            "src/p/plain/a.py": "from p.plain import b\n",
            "src/p/plain/b.py": "from .a import x\n",
        },
        ["src/p/plain/a.py", "src/p/plain/b.py"],
    ),
    "flat modules and a package": (
        {"scripts/a.py": "from p.b import x\n", "scripts/p/__init__.py": "", "scripts/p/b.py": "import a\n"},
        ["scripts/a.py", "scripts/p/b.py"],
    ),
    "two test files": (
        {"tests/test_a.py": "import test_b\n", "tests/test_b.py": "import test_a\n"},
        ["tests/test_a.py", "tests/test_b.py"],
    ),
    "a parent package": (
        {"src/p/__init__.py": "from .q import a\n", "src/p/q/__init__.py": "", "src/p/q/a.py": "from .. import x\n"},
        ["src/p/__init__.py", "src/p/q/a.py"],
    ),
    "a module loaded by its name": (
        {"a.py": "from importlib import import_module\nimport_module('b')\n", "b.py": "import a\n"},
        ["a.py", "b.py"],
    ),
    "a package's module loaded by its name inside a function": (
        {
            "src/p/__init__.py": "",
            "src/p/a.py": "import importlib\n\ndef f():\n    return importlib.import_module('p.b').x\n",
            "src/p/b.py": "from p import a\n",
        },
        ["src/p/a.py", "src/p/b.py"],
    ),
    "the branch a type checker leaves out": (
        {
            "a.py": "from typing import TYPE_CHECKING\nif TYPE_CHECKING:\n    pass\nelse:\n    import b\n",
            "b.py": "import a\n",
        },
        ["a.py", "b.py"],
    ),
    "a circle closing only through another package's start file": (
        {
            "src/p/__init__.py": "from .m import x\n",
            "src/p/m.py": "from q.n import y\nx = y\n",
            "src/p/k.py": "z = 1\n",
            "src/q/__init__.py": "from .n import y\n",
            "src/q/n.py": "from p.k import z\ny = z\n",
        },
        [
            "src/p/__init__.py (run on the way into its package)",
            "src/p/m.py",
            "src/q/__init__.py (run on the way into its package)",
            "src/q/n.py",
        ],
    ),
    "an import inside a function through a start file": (
        {
            "a.py": "def f():\n    from p.m import x\n",
            "src/p/__init__.py": "import a\n",
            "src/p/m.py": "x = 1\n",
        },
        ["a.py", "src/p/__init__.py (run on the way into its package)"],
    ),
    "a folder with no start file on the way adds nothing": (
        {
            "src/p/__init__.py": "from .plain.a import x\n",
            "src/p/plain/a.py": "from q.n import y\nx = y\n",
            "src/p/plain/b.py": "z = 1\n",
            "src/q/__init__.py": "from .n import y\n",
            "src/q/n.py": "from p.plain.b import z\ny = z\n",
        },
        [
            "src/p/__init__.py (run on the way into its package)",
            "src/p/plain/a.py",
            "src/q/__init__.py (run on the way into its package)",
            "src/q/n.py",
        ],
    ),
    "a module git does not track, through its package's start file": (
        {"src/p/__init__.py": "from q import y\n", "src/q.py": "from p._version import version\ny = version\n"},
        ["src/p/__init__.py (run on the way into its package)", "src/q.py"],
    ),
    "a module git does not track, named from a sibling package": (
        {
            "src/p/__init__.py": "",
            "src/p/a/__init__.py": "from ..q import y\n",
            "src/p/q.py": "from .a._version import version\ny = version\n",
        },
        ["src/p/a/__init__.py (run on the way into its package)", "src/p/q.py"],
    ),
    "a folder with no start file named itself": (
        {"src/p/__init__.py": "from q import y\n", "src/p/plain/b.py": "", "src/q.py": "import p.plain\ny = 1\n"},
        ["src/p/__init__.py (run on the way into its package)", "src/q.py"],
    ),
    "a folder with no start file named from another": (
        {
            "src/p/__init__.py": "from q import y\n",
            "src/p/plain/sub/b.py": "",
            "src/q.py": "from p.plain import sub\ny = 1\n",
        },
        ["src/p/__init__.py (run on the way into its package)", "src/q.py"],
    ),
}


@pytest.mark.parametrize(("files", "circle"), FOUND.values(), ids=FOUND)
def test_a_circle_is_printed_with_its_files(tmp_path, files, circle):
    result = circles(repository(tmp_path, files))
    assert result.returncode == 1
    assert [line.strip() for line in result.stdout.splitlines() if line.startswith("  ")] == circle


NOT_FOUND = {
    "an import under TYPE_CHECKING": {
        "a.py": "import typing\nif typing.TYPE_CHECKING:\n    import b\n",
        "b.py": "import a\n",
    },
    "a library whose name a sibling in the package bears": {
        "src/p/__init__.py": "",
        "src/p/plain/json.py": "from p.plain import other\n",
        "src/p/plain/other.py": "import json\n",
    },
    "a library whose name a package inside another bears": {
        "src/app.py": "import redis.asyncio\nfrom redis.asyncio import client\n",
        "tests/__init__.py": "",
        "tests/redis/__init__.py": "import app\n",
    },
    "a library whose name a folder with no start file bears": {
        "src/app.py": "import docs.api\n",
        "docs/conf.py": "import app\n",
    },
    "a package of a library whose name a module bears": {
        "src/app.py": "import yaml.nodes.scalar\n",
        "scripts/yaml.py": "",
        "scripts/nodes/__init__.py": "import app\n",
    },
    "a module loaded by its name under TYPE_CHECKING": {
        "a.py": "import importlib\nimport typing\nif typing.TYPE_CHECKING:\n    importlib.import_module('b')\n",
        "b.py": "import a\n",
    },
    "a name put together at run time": {
        "a.py": "from importlib import import_module\nimport_module(f'{chr(98)}')\n",
        "b.py": "import a\n",
    },
    "no circle": {"a.py": "import b\n", "b.py": "import os\n"},
    "a circle in the copy's folder": {".tai42-lint/a.py": "import b\n", ".tai42-lint/b.py": "import a\n"},
    "the nearer of two files of one name": {
        "one/util.py": "",
        "one/main.py": "import util\n",
        "two/util.py": "import main\n",
        "two/main.py": "",
    },
    "a sibling import runs no start file of its own path": {
        "src/p/__init__.py": "from .q.a import x\n",
        "src/p/q/__init__.py": "",
        "src/p/q/a.py": "from p.q.b import y\nx = y\n",
        "src/p/q/b.py": "y = 1\n",
    },
    "a start file that re-exports only what stays beneath": {
        "src/p/__init__.py": "from .m import x\n",
        "src/p/m.py": "from q.n import y\nx = y\n",
        "src/q/__init__.py": "from .n import y\n",
        "src/q/n.py": "y = 1\n",
    },
}


@pytest.mark.parametrize("files", NOT_FOUND.values(), ids=NOT_FOUND)
def test_what_is_no_circle_passes(tmp_path, files):
    result = circles(repository(tmp_path, files))
    assert (result.returncode, result.stderr) == (0, "")


def test_two_circles_are_printed_apart_the_larger_first(tmp_path):
    result = circles(
        repository(
            tmp_path,
            {
                "a.py": "import b\n",
                "b.py": "import a\n",
                "c.py": "import d, a\n",
                "d.py": "import e\n",
                "e.py": "import c\n",
            },
        )
    )
    assert result.stdout.splitlines() == [
        "3 files reach one another:",
        "  c.py",
        "  d.py",
        "  e.py",
        "2 files reach one another:",
        "  a.py",
        "  b.py",
        "5 Python files read, 2 circles",
    ]


def test_a_file_the_interpreter_cannot_parse_fails_the_run(tmp_path):
    result = circles(repository(tmp_path, {"a.py": "", "bad.py": "def (:\n"}))
    assert result.returncode == 1
    assert "bad.py" in result.stderr
    assert platform.python_version() in result.stderr


def test_a_tracked_file_that_no_longer_stands_is_not_read(tmp_path):
    files = {"a.py": "import b\n", "b.py": "import a\n", "c.py": "import d\n", "d.py": "import c\n"}
    repository(tmp_path, files)
    (tmp_path / "b.py").rename(tmp_path / "moved.py")
    result = circles(tmp_path)
    assert (result.returncode, result.stderr) == (1, "")
    assert result.stdout.splitlines() == [
        "2 files reach one another:",
        "  c.py",
        "  d.py",
        "3 Python files read, 1 circles",
    ]


def test_outside_a_repository_git_s_own_error_shows(tmp_path):
    result = circles(tmp_path)
    assert result.returncode == 1
    assert "not a git repository" in result.stderr


def test_an_untracked_file_is_not_read(tmp_path):
    repository(tmp_path, {"a.py": ""})
    (tmp_path / "bad.py").write_text("def (:\n")
    assert circles(tmp_path).returncode == 0
