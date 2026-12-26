from pathlib import Path

import pytest

from jupyter_workdeck.operations import delete, rename
from jupyter_workdeck.security import (
    SecurityContext,
    WorkdeckSecurityError,
    authorize,
    detect_secrets,
    validate_filename,
)
from jupyter_workdeck.server import ctx_from_session
from jupyter_workdeck.sessions import create_session


def test_session_token_required_and_server_root_used(tmp_path):
    root = tmp_path / 'root'; root.mkdir()
    sess, token = create_session(root, actions=True, editor=True, allow_sensitive=False, max_insert_bytes=1000, max_edit_bytes=1000)
    ctx = ctx_from_session({'session_id': sess.session_id, 'safe_root': str(tmp_path), 'actions': True}, token)
    assert ctx.safe_root == root.resolve()
    assert ctx.allow_actions is True
    with pytest.raises(Exception):
        ctx_from_session({'session_id': sess.session_id}, 'bad.token')


def test_client_cannot_escape_root(tmp_path):
    root = tmp_path / 'root'; root.mkdir()
    outside = tmp_path / 'outside.txt'; outside.write_text('x')
    ctx = SecurityContext(safe_root=root, allow_actions=True)
    with pytest.raises(WorkdeckSecurityError):
        authorize(outside, 'read', ctx)


def test_rename_rejects_paths(tmp_path):
    root = tmp_path / 'root'; root.mkdir()
    f = root / 'a.txt'; f.write_text('x')
    ctx = SecurityContext(safe_root=root, allow_actions=True)
    for name in ['../b.txt', 'sub/b.txt', '', '.', '..', 'a/b']:
        with pytest.raises(Exception):
            validate_filename(name)
    with pytest.raises(Exception):
        rename(f, '../b.txt', ctx)


def test_delete_moves_to_trash(tmp_path):
    f = tmp_path / 'a.txt'; f.write_text('x')
    ctx = SecurityContext(safe_root=tmp_path, allow_actions=True)
    result = delete(f, ctx)
    assert not f.exists()
    trash = Path(result['trashed_to'])
    assert trash.exists()
    assert '.jupyter-workdeck' in trash.parts and 'trash' in trash.parts


def test_sensitive_paths_blocked(tmp_path):
    ssh = tmp_path / '.ssh'; ssh.mkdir()
    key = ssh / 'id_rsa'; key.write_text('secret')
    ctx = SecurityContext(safe_root=tmp_path, allow_actions=True)
    with pytest.raises(WorkdeckSecurityError):
        authorize(key, 'read', ctx)


def test_secret_detector_common_tokens():
    assert detect_secrets('GITHUB_TOKEN=ghp_' + 'A'*35)
    assert detect_secrets('SLACK=xoxb-' + '1'*30)
    assert detect_secrets('API_KEY="AIza' + 'A'*25 + '"')
