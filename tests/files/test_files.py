from __future__ import annotations

import base64
import io
import os
import threading
import unicodedata
import zipfile
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace

import pytest

from jupyter_workdeck import operations, transfers, workspaces
from jupyter_workdeck.security import SecurityContext, WorkdeckSecurityError, authorize
from jupyter_workdeck.server import _require_action_scope
from jupyter_workdeck.tree import list_dir


@pytest.fixture
def ctx(tmp_path):
    root = tmp_path / "project"
    root.mkdir()
    return SecurityContext(root, allow_actions=True)


def test_paging_and_fingerprint(ctx):
    root = ctx.safe_root
    for name in ("a", "B", "a2", "b2", "C", ".dot", ".env"):
        (root / name).write_text(name)
    (root / ".jupyter-workdeck").mkdir()
    first = list_dir(root, ctx, 2)
    assert first["total"] == 5 and first["hidden"] == 2 and first["truncated"]
    assert [i["name"] for i in first["items"]] == ["a", "a2"]
    assert list_dir(root, ctx, 2)["fingerprint"] == first["fingerprint"]
    (root / "a").write_text("external change")
    assert list_dir(root, ctx, 2)["fingerprint"] != first["fingerprint"]
    last = list_dir(root, ctx, 2, offset=4)
    assert last["offset"] == 4 and not last["truncated"]
    (root / "C").unlink()
    assert list_dir(root, ctx, 2, offset=4)["offset"] == 2
    visible = list_dir(root, ctx, show_hidden=True)
    assert visible["total"] == 6 and ".jupyter-workdeck" not in {
        i["name"] for i in visible["items"]
    }
    assert next(i for i in visible["items"] if i["name"] == ".env")["blocked"]


@pytest.mark.skipif(os.name == "nt", reason="POSIX symlink fixture")
def test_bad_link_does_not_break_watch(ctx):
    root = ctx.safe_root
    (root / "cycle").symlink_to(root / "cycle")
    (root / "ok").write_text("ok")
    assert "ok" in [item["name"] for item in list_dir(root, ctx)["items"]]


def test_nfd_entry_stays_distinct(ctx):
    root = ctx.safe_root
    nfc = root / "é.txt"
    nfd = root / unicodedata.normalize("NFD", nfc.name)
    nfc.write_text("first")
    if nfd.exists():
        pytest.skip("filesystem normalizes names")
    nfd.write_text("second")
    assert authorize(nfd, "read", ctx).read_text() == "second"


def test_changes_partial(ctx):
    root = ctx.safe_root
    f = root / "draft.txt"
    f.write_text("1")
    request = {"files": [str(f), str(root / ".env"), str(root / "gone")]}
    old = transfers.changes(ctx, request)["stamps"]
    assert old[str(f)] and old[str(root / ".env")] is None and old[str(root / "gone")] is None
    f.write_text("changed")
    assert old[str(f)] != transfers.changes(ctx, request)["stamps"][str(f)]
    f.unlink()
    assert transfers.changes(ctx, request)["stamps"][str(f)] is None
    with pytest.raises(ValueError):
        transfers.changes(ctx, {"files": ["x"] * 65})


@pytest.mark.parametrize("operation", ["move", "copy"])
def test_folder_batch(ctx, operation):
    root = ctx.safe_root
    (root / "dest").mkdir()
    a = root / "one"
    (a / "nested").mkdir(parents=True)
    (a / "nested" / "a").write_bytes(b"\0\1")
    (a / "script.sh").write_text("#!/bin/sh")
    (a / "script.sh").chmod(0o750)
    b = root / "b"
    b.write_text("B")
    request = {"path": "dest", "sources": ["one", "b"], "operation": operation}
    (root / "dest/b").write_text("existing")
    with pytest.raises(FileExistsError):
        transfers.transfer(ctx, request)
    assert (root / "dest/b").read_text() == "existing" and not (root / "dest/one").exists()
    (root / "dest/b").unlink()
    assert len(transfers.transfer(ctx, request)["completed"]) == 2
    assert a.exists() == b.exists() == (operation == "copy")
    assert (root / "dest/one/nested/a").read_bytes() == b"\0\1"
    assert os.access(root / "dest/one/script.sh", os.X_OK)
    name, data = transfers.download(ctx, {"sources": ["dest"]})
    assert name == "dest.zip"
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        assert z.read("dest/b") == b"B" and z.read("dest/one/nested/a") == b"\0\1"


@pytest.mark.parametrize("bad", ["internal", "external", "sensitive", "loop"])
@pytest.mark.skipif(os.name == "nt", reason="POSIX symlink fixture")
def test_nested_protection(ctx, bad):
    root = ctx.safe_root
    src = root / "source"
    src.mkdir()
    (root / "d").mkdir()
    (root / "a").write_text("private")
    if bad == "sensitive":
        (src / ".env").write_text("private")
    else:
        (src / "alias").symlink_to(
            {"internal": root / "a", "external": root.parent, "loop": src / "alias"}[bad]
        )
    with pytest.raises(WorkdeckSecurityError):
        transfers.download(ctx, {"sources": ["source"]})
    with pytest.raises(WorkdeckSecurityError):
        operations.duplicate(src, ctx)
    with pytest.raises(WorkdeckSecurityError):
        transfers.transfer(ctx, {"sources": ["source"], "operation": "copy", "path": "d"})
    assert not (root / "source_copy").exists() and not list((root / "d").iterdir())


@pytest.mark.skipif(os.name == "nt", reason="POSIX symlink fixture")
def test_indirect_write(ctx):
    root = ctx.safe_root
    (root / "folder").mkdir()
    (root / "alias").symlink_to(root / "folder")
    with pytest.raises(WorkdeckSecurityError):
        operations.touch(root / "alias/test", ctx)


def test_exclusive_race(ctx):
    root = ctx.safe_root
    barrier = threading.Barrier(6)

    def race(n):
        temp = root / str(n)
        temp.write_text(str(n))
        barrier.wait()
        try:
            transfers.move_new(temp, root / "result")
        except FileExistsError:
            return False
        return True

    with ThreadPoolExecutor(6) as pool:
        won = list(pool.map(race, range(6)))
    assert sum(won) == 1
    assert (root / "result").read_text() == str(won.index(True))


def test_upload(ctx, monkeypatch):
    req = {
        "name": "local.dat",
        "path": str(ctx.safe_root),
        "content": base64.b64encode(b"\x00\xff").decode(),
    }
    with pytest.raises(WorkdeckSecurityError):
        transfers.upload(replace(ctx, allow_actions=False), req)
    for name in ("../a", ".env", "x/y", "file."):
        with pytest.raises(WorkdeckSecurityError):
            transfers.upload(ctx, {**req, "name": name})
    with pytest.raises(ValueError):
        transfers.upload(ctx, {**req, "content": "!"})
    assert transfers.upload(ctx, req)["bytes"] == 2
    with pytest.raises(FileExistsError):
        transfers.upload(ctx, req)
    assert (ctx.safe_root / "local.dat").read_bytes() == b"\x00\xff"
    monkeypatch.setattr(transfers, "UPLOAD_LIMIT", 1)
    with pytest.raises(ValueError):
        transfers.upload(ctx, {**req, "name": "different.dat"})


def test_transfer_limits(ctx, monkeypatch):
    (ctx.safe_root / "a").write_bytes(b"1234")
    (ctx.safe_root / "dest").mkdir()
    monkeypatch.setattr(transfers, "COPY_LIMIT", 3)
    with pytest.raises(ValueError):
        transfers.transfer(ctx, {"sources": ["a"], "path": "dest", "operation": "copy"})
    for paths in (["dest", "dest/a"], ["."], ["a", "a"], [], ["a"] * 101):
        with pytest.raises((WorkdeckSecurityError, ValueError)):
            transfers.download(ctx, {"sources": paths})
    with pytest.raises(ValueError):
        transfers.transfer(ctx, {"sources": ["dest"], "path": "dest", "operation": "move"})


@pytest.mark.parametrize(
    "action",
    [
        "changes",
        "upload",
        "transfer",
        "download",
        "workspace_diagnostics",
        "workspace_slots",
        "jobs_history",
    ],
)
def test_scopes(ctx, action):
    with pytest.raises(WorkdeckSecurityError):
        _require_action_scope(action, ctx)


def test_terminal_preferences(ctx):
    value = workspaces.clean_layout(
        ctx,
        {"labels": {"terminal": "Python"}, "fonts": {"terminal": 31, "terminal3": 1}, "rail": True},
    )
    assert value["rail"] and value["fonts"] == dict(terminal=28, terminal2=13, terminal3=9)
    assert value["labels"] == {"terminal": "Python"}
    with pytest.raises(ValueError):
        workspaces.clean_layout(ctx, {"labels": {"terminal": "wrong\nname"}})
