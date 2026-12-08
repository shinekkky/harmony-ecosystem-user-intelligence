import importlib
from pathlib import Path


def test_package_imports_from_src_layout() -> None:
    package = importlib.import_module("harmony_intelligence")
    source = Path(__file__).resolve().parents[2] / "src"
    assert package.__file__ is not None
    assert Path(package.__file__).resolve().is_relative_to(source)
