import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_demo_notebook_exists_and_has_no_outputs():
    nb_path = ROOT / "examples" / "workdeck_demo.ipynb"
    assert nb_path.exists()
    data = json.loads(nb_path.read_text(encoding="utf-8"))
    assert data["nbformat"] == 4
    assert any("monitor" in "".join(cell.get("source", [])) for cell in data["cells"])
    assert any("workspace(" in "".join(cell.get("source", [])) for cell in data["cells"])
    assert any("terminal" in "".join(cell.get("source", [])) for cell in data["cells"])
    for cell in data["cells"]:
        if cell.get("cell_type") == "code":
            assert cell.get("outputs", []) == []
            assert cell.get("execution_count") is None


def test_docs_exist():
    for name in [
        "QUICKSTART.md",
        "INSTALLATION.md",
        "STYLES.md",
        "MANUAL_TEST_20_STEPS.md",
    ]:
        path = ROOT / "docs" / name
        assert path.exists()
        assert len(path.read_text(encoding="utf-8")) > 200
