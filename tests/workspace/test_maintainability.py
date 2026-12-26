from pathlib import Path

import pytest

from jupyter_workdeck.ui import JS, PATH_UTILS_JS, build_app
from jupyter_workdeck.validation import (
    RequestValidationError,
    bounded_int,
    bounded_text,
    require_mapping,
)


def test_frontend_path_utilities_are_modularized_and_loaded_first(tmp_path):
    assert "WorkdeckPathUtils" in PATH_UTILS_JS
    assert "globalThis.WorkdeckPathUtils" in JS
    html = build_app(tmp_path, __import__('jupyter_workdeck.security', fromlist=['SecurityContext']).SecurityContext(tmp_path))
    assert html.index(PATH_UTILS_JS) < html.index(JS)


def test_request_body_must_be_mapping():
    assert require_mapping(None) == {}
    with pytest.raises(RequestValidationError, match="JSON object"):
        require_mapping([1, 2, 3])


def test_bounded_text_rejects_wrong_type_and_oversize():
    with pytest.raises(RequestValidationError, match="must be a string"):
        bounded_text({"query": 3}, "query", max_length=10)
    with pytest.raises(RequestValidationError, match="10-character"):
        bounded_text({"query": "x" * 11}, "query", max_length=10)


def test_bounded_int_enforces_range_and_rejects_bool():
    assert bounded_int({"rows": "24"}, "rows", default=10, minimum=2, maximum=100) == 24
    with pytest.raises(RequestValidationError, match="must be an integer"):
        bounded_int({"rows": True}, "rows", default=10, minimum=2, maximum=100)
    with pytest.raises(RequestValidationError, match="between 2 and 100"):
        bounded_int({"rows": 101}, "rows", default=10, minimum=2, maximum=100)


def test_frontend_tooling_files_are_present():
    root = Path(__file__).resolve().parents[2]
    assert (root / "package.json").is_file()
    assert (root / "eslint.config.js").is_file()
    assert (root / "frontend_tests" / "path_utils.test.js").is_file()
    assert "pyright" in (root / "pyproject.toml").read_text(encoding="utf-8")
