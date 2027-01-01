import json
import subprocess

from consumer import REPOSITORY, python_consumer

# The override is an error from `standard` up, the untyped parameter in `strict` alone.
SOURCE = """class Base:
    def run(self, name: str) -> None: ...


class Child(Base):
    def run(self, name: int) -> None: ...


def untyped(value): ...
"""


def test_a_consumer_is_checked_in_the_standard_mode(tmp_path):
    root = python_consumer(tmp_path, {"app.py": SOURCE})
    result = subprocess.run(
        [REPOSITORY / ".venv/bin/pyright", "--outputjson"], cwd=root, capture_output=True, text=True, check=False
    )
    found = json.loads(result.stdout)["generalDiagnostics"]
    assert [(finding["rule"], finding["severity"]) for finding in found] == [
        ("reportIncompatibleMethodOverride", "error")
    ]
