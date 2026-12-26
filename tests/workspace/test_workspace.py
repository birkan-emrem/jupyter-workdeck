"""Regression cases for the 1.0 workspace and editor."""

from __future__ import annotations

import json
import os
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace

import pytest

from jupyter_workdeck import assets, operations, panels, snapshots, workspaces
from jupyter_workdeck.apps_cli import build_parser
from jupyter_workdeck.security import SecurityContext, WorkdeckSecurityError
from jupyter_workdeck.server import _require_action_scope
from jupyter_workdeck.terminal_sessions import start_terminal, stop_terminal


@pytest.fixture
def ctx(tmp_path, monkeypatch):
    folder = tmp_path / "project"
    folder.mkdir()
    monkeypatch.setattr(workspaces, "JUPYTER_WORKDECK_STATE_DIR", tmp_path / "account")
    return SecurityContext(
        folder, allow_actions=True, editor=True, scopes=frozenset({"workspace.key." + "a" * 64})
    )


def test_checkpoint_preserves_draft_without_writing_file(ctx, tmp_path):
    p = ctx.safe_root / "sample.txt"
    p.write_text("before")
    original = operations.read_for_editor(p, ctx)
    state = {
        "first": "desktop",
        "second": "terminal3",
        "layout": "rows",
        "ratio": 60,
        "files": {
            "tabs": [
                {
                    "kind": "editor",
                    "name": p.name,
                    "path": str(p),
                    "revision": original["revision"],
                    "draft": "changed",
                    "capability": "private",
                }
            ]
        },
        "sessionId": "private",
    }
    assert workspaces.checkpoint("workspace_load", {}, ctx)["revision"] == 0
    body = {"revision": 0, "state": state}
    assert workspaces.checkpoint("workspace_save", body, ctx)["revision"] == 1
    assert p.read_text() == "before"
    file = next((tmp_path / "account" / "workspaces").glob("*.json"))
    assert "private" not in file.read_text()
    if os.name == "posix":
        assert file.stat().st_mode & 0o077 == 0
    p.write_text("external")
    saved = workspaces.checkpoint("workspace_load", {}, ctx)
    assert saved["state"]["second"] == "terminal3"
    tab = saved["state"]["files"]["tabs"][0]
    assert tab["draft"] == "changed"
    with pytest.raises(RuntimeError, match="changed"):
        operations.atomic_write(p, tab["draft"], ctx, expected_revision=tab["revision"])
    with pytest.raises(ValueError, match="newer checkpoint"):
        workspaces.checkpoint("workspace_save", body, ctx)
    assert p.read_text() == "external"
    assert workspaces.checkpoint("workspace_load", {}, ctx) == saved


def test_checkpoint_collision_has_one_winner(ctx):
    def save(i):
        try:
            return workspaces.checkpoint(
                "workspace_save", {"state": {"ratio": 40 + i}, "revision": 0}, ctx
            )["revision"]
        except ValueError as exc:
            assert "newer checkpoint" in str(exc)
            return 0

    with ThreadPoolExecutor(max_workers=5) as pool:
        assert sum(pool.map(save, range(5))) == 1


@pytest.mark.parametrize(
    "data",
    [
        {"first": "other"},
        {"first": "desktop", "second": "desktop"},
        {"layout": "rows"},
        {"layout": "single", "second": "jobs"},
        {"files": {"cwd": "../"}},
        {"files": {"tabs": [{"kind": "editor", "path": "../other"}]}},
        {"files": {"tabs": [{"kind": "editor", "path": "ok", "draft": "x"}]}},
        {"files": {"tabs": [{"kind": "untitled"}] * 33}},
        {"app": "../bad"},
    ],
)
def test_bad_layout_does_not_replace_checkpoint(ctx, data):
    workspaces.checkpoint("workspace_save", {"state": {}, "revision": 0}, ctx)
    with pytest.raises((WorkdeckSecurityError, ValueError)):
        workspaces.checkpoint("workspace_save", {"state": data, "revision": 1}, ctx)
    assert workspaces.checkpoint("workspace_load", {}, ctx)["revision"] == 1


def test_access_and_identity(ctx):
    with pytest.raises(WorkdeckSecurityError):
        workspaces.checkpoint("workspace_load", {}, replace(ctx, scopes=frozenset()))
    with pytest.raises(WorkdeckSecurityError):
        workspaces.clean_layout(
            replace(ctx, editor=False), {"files": {"tabs": [{"kind": "untitled", "draft": "x"}]}}
        )
    for action in (
        "workspace_save",
        "workspace_load",
        "jobs_status",
        "jobs_confirm",
        "jobs_prepare",
        "jobs_gpu",
    ):
        with pytest.raises(WorkdeckSecurityError):
            _require_action_scope(action, ctx)


def test_unknown_format_preserved(ctx, tmp_path):
    workspaces.checkpoint("workspace_save", {"state": {}, "revision": 0}, ctx)
    path = next((tmp_path / "account" / "workspaces").glob("*.json"))
    path.write_text('{"schema":999}')
    with pytest.raises(ValueError, match="format"):
        workspaces.checkpoint("workspace_save", {"state": {}, "revision": 1}, ctx)
    assert json.loads(path.read_text()) == {"schema": 999}


def test_public_assets_and_payload():
    for name in assets.PUBLIC_ASSETS:
        assert len(assets.asset(name)) > 30
    with pytest.raises(FileNotFoundError):
        assets.asset("../constants.py")
    config = {"name": "Calculation </script> & Δ"}
    document = assets.panel_document("workspace", config)
    assert assets.extract_payload(document) == config
    assert "Calculation </script>" not in document
    assert assets.compact("workspace", document) == document


def test_layout_rejects_empty_name():
    with pytest.raises(ValueError):
        panels.workspace("   ")


@pytest.mark.parametrize(
    "source,extra",
    [("host", []), ("conda", ["--environment", "viz"]), ("module", ["--module", "vmd"])],
)
def test_apps_dispatch(source, extra):
    result = build_parser().parse_args(
        ["add", source, "--id", "vmd", "--title", "VMD", "--command", "vmd", *extra]
    )
    assert (result.operation, result.source, result.command) == ("add", source, "vmd")


def test_private_backups_preserve_modes_and_crlf(ctx):
    p = ctx.safe_root / "run.sh"
    p.write_bytes(b"#!/bin/sh\r\necho before\r\n")
    p.chmod(0o750)
    before = operations.read_for_editor(p, ctx)
    assert before["content"].endswith("before\n")
    operations.atomic_write(p, "#!/bin/sh\necho after\n", ctx, expected_revision=before["revision"])
    assert p.read_bytes() == b"#!/bin/sh\r\necho after\r\n"
    entry = operations.list_backups(p, ctx)["entries"][0]
    if os.name == "posix":
        assert p.stat().st_mode & 0o777 == 0o750
        assert (ctx.safe_root / entry["backup_path"]).stat().st_mode & 0o077 == 0
    operations.restore_backup(p, ctx, entry["id"])
    assert p.read_bytes() == b"#!/bin/sh\r\necho before\r\n"
    if os.name == "posix":
        assert p.stat().st_mode & 0o777 == 0o750


def test_concurrent_same_name_backups_and_restore(ctx):
    paths = [ctx.safe_root / str(i) / "input.txt" for i in range(8)]
    for i, p in enumerate(paths):
        p.parent.mkdir()
        p.write_text(f"initial {i}")
    with ThreadPoolExecutor(max_workers=8) as pool:
        list(pool.map(lambda p: operations.atomic_write(p, "new", ctx), paths))
    rows = [operations.list_backups(p, ctx)["entries"][0] for p in paths]
    assert len({row["backup_path"] for row in rows}) == 8
    for i, (p, row) in enumerate(zip(paths, rows)):
        operations.restore_backup(p, ctx, row["id"])
        assert p.read_text() == f"initial {i}"


def test_polling_coalesces_scans(ctx, monkeypatch):
    real = snapshots.scan
    calls = []

    def count(*args):
        calls.append(1)
        time.sleep(0.01)
        return real(*args)

    monkeypatch.setattr(snapshots, "scan", count)
    p = ctx.safe_root / "data"
    p.write_text("test")
    with ThreadPoolExecutor(max_workers=6) as pool:
        rows = list(pool.map(snapshots.snapshot, [ctx.safe_root] * 6))
    assert len(calls) == 1 and rows[0][0]["files"] == 1
    snapshots.invalidate(ctx.safe_root)
    snapshots.snapshot(ctx.safe_root)
    assert len(calls) == 2


@pytest.mark.skipif(os.name != "posix", reason="POSIX PTY required")
def test_terminal_slots_and_reattach(ctx):
    started = []
    try:
        for slot in ("left", "right", "left"):
            started.append(start_terminal(ctx.safe_root, shell="/bin/sh", slot=slot))
        assert started[0]["pid"] != started[1]["pid"]
        assert started[0]["pid"] == started[2]["pid"] and started[2]["reused"]
    finally:
        for key in {t["terminal_id"] for t in started}:
            stop_terminal(key, ctx.safe_root)


@pytest.mark.parametrize("damaged", ["{", "{}", '["bad"]'])
def test_preserve_damaged_backup_index(ctx, damaged):
    p = ctx.safe_root / "sample.txt"
    p.write_text("original")
    index = operations._backup_index_path(ctx)
    index.write_text(damaged)
    with pytest.raises(WorkdeckSecurityError, match="recovery index"):
        operations.atomic_write(p, "would replace", ctx)
    assert index.read_text() == damaged
    assert p.read_text() == "original"
    assert not list(index.parent.glob("*.bak"))


def test_preserve_damaged_trash_index(ctx):
    p = ctx.safe_root / "sample.txt"
    p.write_text("original")
    index = operations._trash_index_path(ctx)
    index.write_text("[")
    with pytest.raises(WorkdeckSecurityError, match="recovery index"):
        operations.delete(p, ctx)
    assert index.read_text() == "["
    assert p.read_text() == "original"


def test_failed_restore_returns_to_trash(ctx, monkeypatch):
    p = ctx.safe_root / "sample.txt"
    p.write_text("original")
    receipt = operations.delete(p, ctx)

    def unavailable(*args):
        raise OSError("no space")

    with monkeypatch.context() as m:
        m.setattr(operations, "_write_trash_index", unavailable)
        with pytest.raises(OSError, match="no space"):
            operations.restore_from_trash(receipt["trash_id"], ctx)
    assert not p.exists()
    assert operations.list_trash(ctx)["entries"][0]["id"] == receipt["trash_id"]
    operations.restore_from_trash(receipt["trash_id"], ctx)
    assert p.read_text() == "original"


def test_translate_window_origin_into_root_coordinates(monkeypatch):
    from types import SimpleNamespace
    from unittest.mock import Mock, call

    from jupyter_workdeck.gui_runtime.x11_registry import move_window_inside_x11

    display = pytest.importorskip("Xlib.display")
    root = Mock()
    window = Mock()
    window.get_geometry.return_value = SimpleNamespace(width=300, height=200)
    root.translate_coords.side_effect = [
        SimpleNamespace(x=210, y=120),
        SimpleNamespace(x=210, y=120),
    ]
    connection = Mock()
    connection.screen.return_value = SimpleNamespace(root=root)
    connection.create_resource_object.return_value = window
    monkeypatch.setattr(display, "Display", lambda name: connection)
    result = move_window_inside_x11(":fixture", 11, 1200, 900)
    assert result["fully_visible"] and not result["moved"]
    assert (result["x"], result["y"]) == (210, 120)
    assert root.translate_coords.call_args_list == [call(window, 0, 0)] * 2
    window.configure.assert_not_called()
    connection.close.assert_called_once()


def test_terminal_stream_positions_are_independent(monkeypatch, ctx):
    from unittest.mock import Mock

    from jupyter_workdeck.terminal_sessions import TerminalSession

    t = TerminalSession("id", ctx.safe_root, "/bin/sh", -1, Mock(), slot="managed")
    monkeypatch.setattr(t, "_drain", Mock(side_effect=["text", " and more", "", "", "x" * 140000]))
    assert t.read_since(1024, 0) == ("text", 4)
    assert t.read_since(1024, 0) == ("text and more", 13)
    assert t.read_since(1024, 4) == (" and more", 13)
    assert t.read_since(1024, 13) == ("", 13)
    data, _ = t.read_since(1024, 13)
    assert "expired" in data
    assert len(t.recent_output) == 131072
    assert len(t.replay()["history"]) == 16384
