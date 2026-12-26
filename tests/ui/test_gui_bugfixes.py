from jupyter_workdeck.operations import atomic_write, diff_backup, list_backups
from jupyter_workdeck.security import SecurityContext
from jupyter_workdeck.ui import build_app


def test_read_only_frontend_keeps_live_read_features(tmp_path):
    (tmp_path / "hello.txt").write_text("hello", encoding="utf-8")
    ctx = SecurityContext(safe_root=tmp_path, allow_actions=False, editor=False)
    html = build_app(tmp_path, ctx, actions=False, editor=False, session=True, watch=True, snapshot=True)
    # v1.1.0 accidentally gated read-only preview/session/watch behind P.actions.
    assert "Static mode. Enable actions for live preview/edit" not in html
    assert "if(!P.actions||!P.sessionLens)return" not in html
    assert "if((P.watch||P.sessionLens)&&P.actions" not in html
    assert "async function preview(it){state.selected=it;try{let j=await api(ACTIONS.PREVIEW" in html
    assert "async function loadSessionLens(){if(!P.sessionLens)return" in html


def test_backup_diff_available_without_write_actions(tmp_path):
    target = tmp_path / "note.txt"
    target.write_text("old\n", encoding="utf-8")
    write_ctx = SecurityContext(safe_root=tmp_path, allow_actions=True, editor=True)
    atomic_write(target, "new\n", write_ctx, None)
    assert list_backups(target, write_ctx)["entries"]

    read_ctx = SecurityContext(safe_root=tmp_path, allow_actions=False, editor=False)
    result = diff_backup(target, read_ctx)
    assert result["backup"] is not None
    assert "-old" in result["diff"] or "+new" in result["diff"]
