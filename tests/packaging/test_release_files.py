import json
from pathlib import Path

import pytest

from jupyter_workdeck import __version__
from scripts.release_check import extract_version
from scripts.release_files import check_file, public_files


def test_release_version_matches_all_build_inputs():
    root = Path(__file__).resolve().parents[2]
    version = extract_version()
    assert __version__ == version
    npm = version.replace("rc", "-rc.")
    assert json.loads((root / "package.json").read_text())["version"] == npm
    lock = json.loads((root / "package-lock.json").read_text())
    assert lock["version"] == lock["packages"][""]["version"] == npm
    assert (root / "README.md").read_text(encoding="utf-8").count(
        "jupyter_workdeck-" + version
    ) >= 1


@pytest.mark.parametrize(
    "contents",
    [
        b"/home/" + b"example/data",
        b"/Users/" + b"example/data",
        b"-----BEGIN " + b"PRIVATE KEY-----",
        b"private-example",
    ],
)
def test_private_content_is_rejected_without_printing_values(contents):
    with pytest.raises(ValueError) as err:
        check_file("example.txt", contents, ["private-example"])
    assert contents.decode() not in str(err.value)


def test_reject_unknown_files_and_executed_notebooks(tmp_path):
    demo = tmp_path / "examples"
    demo.mkdir()
    (demo / ".env").touch()
    with pytest.raises(ValueError):
        list(public_files(tmp_path))
    with pytest.raises(ValueError):
        check_file("demo.ipynb", b'{"cells":[{"execution_count":1}]}', [])


def test_documentation_links_and_notebook_imports():
    import ast
    import re

    root = Path(__file__).resolve().parents[2]
    pages = [*root.glob("*.md"), *(root / "docs").glob("*.md")]
    for page in pages:
        text = page.read_text(encoding="utf-8")
        for url in re.findall(r"\]\(([^)]+)\)", text):
            path = url.split("#")[0]
            if path and "://" not in path:
                assert (page.parent / path).exists(), (page, url)
        for snippet in re.findall(r"```python\n(.*?)```", text, re.S):
            for node in ast.walk(ast.parse(snippet)):
                if isinstance(node, ast.ImportFrom) and node.module == "jupyter_workdeck":
                    assert [item.name for item in node.names] == ["workspace"], page
