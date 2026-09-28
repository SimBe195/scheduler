"""The model layer must not depend on the UI toolkit.

Keeping PySide6 out of ``src/*.py`` and ``src/io/serialize.py`` is what lets
the schedule rules be read, tested and reused without a Qt application. The
check is a walk of the import statements rather than a grep, so a PySide6
import cannot sneak in inside a function body either.
"""

import ast
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parent.parent / "src"

# Everything that paints, or that Qt itself calls, lives in views/ or is the
# PDF renderer; those are the interface and may speak Qt.
TOOLKIT_LAYER = {SRC / "views", SRC / "io" / "export_pdf.py", SRC / "main.py"}


def model_modules() -> list[Path]:
    return sorted(
        path
        for path in SRC.rglob("*.py")
        if not any(path == allowed or allowed in path.parents for allowed in TOOLKIT_LAYER)
    )


def imported_modules(path: Path) -> set[str]:
    names: set[str] = set()
    for node in ast.walk(ast.parse(path.read_text())):
        if isinstance(node, ast.Import):
            names.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module is not None and node.level == 0:
            names.add(node.module)
    return names


def test_there_are_model_modules_to_check():
    assert len(model_modules()) > 5


@pytest.mark.parametrize("path", model_modules(), ids=lambda path: str(path.relative_to(SRC)))
def test_no_toolkit_import(path):
    toolkit = {name for name in imported_modules(path) if name.split(".")[0] == "PySide6"}
    assert not toolkit, f"{path.relative_to(SRC)} imports {sorted(toolkit)}"
