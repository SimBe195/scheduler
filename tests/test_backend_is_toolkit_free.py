"""The model layer must not depend on the UI toolkit.

Keeping PySide6 out of ``src/*.py`` and ``src/io/serialize.py`` is what lets
the schedule rules be read, tested and reused without a Qt application. The
check walks import statements, including relative imports inside functions.
"""

import ast
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parent.parent / "src"

# Everything that paints, or that Qt itself calls, lives in views/ or is the
# PDF renderer; those are the interface and may speak Qt.
TOOLKIT_LAYER = {SRC / "views", SRC / "io" / "export_pdf.py"}


def model_modules() -> list[Path]:
    return sorted(
        path
        for path in SRC.rglob("*.py")
        if not any(path == allowed or allowed in path.parents for allowed in TOOLKIT_LAYER)
    )


def imported_modules(path: Path, root: Path = SRC) -> set[str]:
    names: set[str] = set()
    package = ["src", *path.relative_to(root).parts[:-1]]
    for node in ast.walk(ast.parse(path.read_text())):
        if isinstance(node, ast.Import):
            names.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                prefix = package[: len(package) - node.level + 1]
                module = ".".join([*prefix, *(node.module.split(".") if node.module else [])])
            else:
                module = node.module or ""
            names.add(module)
            names.update(f"{module}.{alias.name}" for alias in node.names if alias.name != "*")
    return names


def toolkit_imports(path: Path, root: Path = SRC) -> set[str]:
    return {
        name
        for name in imported_modules(path, root)
        if name.split(".")[0] == "PySide6"
        or name == "src.views"
        or name.startswith("src.views.")
        or name == "src.io.export_pdf"
    }


def test_there_are_model_modules_to_check():
    assert len(model_modules()) > 5


@pytest.mark.parametrize("path", model_modules(), ids=lambda path: str(path.relative_to(SRC)))
def test_no_toolkit_import(path):
    toolkit = toolkit_imports(path)
    assert not toolkit, f"{path.relative_to(SRC)} imports {sorted(toolkit)}"


def test_relative_view_import_is_rejected(tmp_path):
    module = tmp_path / "manager.py"
    module.write_text("from .views.schedule_layout import TIME_START\n")
    assert "src.views.schedule_layout" in toolkit_imports(module, tmp_path)
    module.write_text("from . import views\n")
    assert toolkit_imports(module, tmp_path) == {"src.views"}
