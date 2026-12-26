from jupyter_workdeck.operations import (
    atomic_write,
    delete,
    duplicate,
    mkdir,
    read_for_editor,
    rename,
    touch,
)
from jupyter_workdeck.security import SecurityContext


def test_write_read_and_file_ops(tmp_path):
    ctx = SecurityContext(mode="safe", safe_root=tmp_path, allow_actions=True)
    f = tmp_path / "a.txt"
    touch(f, ctx)
    atomic_write(f, "hello", ctx)
    assert read_for_editor(f, ctx)["content"] == "hello"
    rename(f, "b.txt", ctx)
    b = tmp_path / "b.txt"
    assert b.exists()
    duplicate(b, ctx)
    assert (tmp_path / "b_copy.txt").exists()
    mkdir(tmp_path / "d", ctx)
    assert (tmp_path / "d").is_dir()
    delete(b, ctx)
    assert not b.exists()
