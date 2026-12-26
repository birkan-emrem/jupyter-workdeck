from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

import jupyter_workdeck.sessions as sessions
from jupyter_workdeck.preview import preview_file
from jupyter_workdeck.security import SecurityContext


def test_concurrent_secret_creation_uses_one_secret(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    secret_path = tmp_path / ".jupyter-workdeck" / "capability_secret"
    monkeypatch.setattr(sessions, "_SECRET_PATH", secret_path)

    with ThreadPoolExecutor(max_workers=12) as pool:
        values = list(pool.map(lambda _: sessions._load_secret(), range(48)))

    assert len(set(values)) == 1
    assert secret_path.read_bytes() == values[0]
    assert len(values[0]) >= 32


def test_invalid_existing_secret_is_not_silently_replaced(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    secret_path = tmp_path / ".jupyter-workdeck" / "capability_secret"
    secret_path.parent.mkdir()
    secret_path.write_bytes(b"short")
    monkeypatch.setattr(sessions, "_SECRET_PATH", secret_path)

    with pytest.raises(RuntimeError, match="capability secret is invalid"):
        sessions._load_secret()

    assert secret_path.read_bytes() == b"short"


def test_large_json_preview_reads_only_bounded_prefix(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    path = tmp_path / "large.json"
    path.write_text('{"payload":"' + ('x' * 50_000) + '"}', encoding="utf-8")
    ctx = SecurityContext(safe_root=tmp_path)
    original_open = Path.open
    read_sizes: list[int] = []

    class TrackingReader:
        def __init__(self, wrapped):
            self.wrapped = wrapped

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return self.wrapped.__exit__(*args)

        def read(self, size=-1):
            read_sizes.append(size)
            return self.wrapped.read(size)

    def tracking_open(self: Path, *args, **kwargs):
        wrapped = original_open(self, *args, **kwargs)
        if self == path and args and args[0] == "rb":
            return TrackingReader(wrapped)
        return wrapped

    monkeypatch.setattr(Path, "open", tracking_open)
    result = preview_file(path, ctx, max_bytes=128, allow_large=True)

    assert result["kind"] == "text"
    assert result["truncated"] is True
    assert read_sizes == [129]
    assert len(result["text"].encode("utf-8")) <= 128


def test_json_preview_handles_utf8_cutoff_without_overreading(tmp_path: Path) -> None:
    path = tmp_path / "unicode.json"
    path.write_text('{"value":"' + ('é' * 100) + '"}', encoding="utf-8")
    result = preview_file(path, SecurityContext(safe_root=tmp_path), max_bytes=31, allow_large=True)

    assert result["kind"] == "text"
    assert result["truncated"] is True
    assert "\ufffd" in result["text"] or len(result["text"].encode("utf-8")) <= 33


def test_small_valid_and_malformed_json_preview_behavior(tmp_path: Path) -> None:
    valid = tmp_path / "valid.json"
    malformed = tmp_path / "malformed.json"
    valid.write_text('{"a":1}', encoding="utf-8")
    malformed.write_text('{"a":', encoding="utf-8")
    ctx = SecurityContext(safe_root=tmp_path)

    valid_result = preview_file(valid, ctx)
    malformed_result = preview_file(malformed, ctx)

    assert valid_result["kind"] == "json"
    assert valid_result["text"] == '{\n  "a": 1\n}'
    assert malformed_result["kind"] == "text"
    assert malformed_result["truncated"] is False
