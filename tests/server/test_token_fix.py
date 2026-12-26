from jupyter_workdeck.sessions import create_session, get_session


def test_token_payload_reconstructs_session_without_registry(tmp_path):
    sess, token = create_session(tmp_path, actions=True, editor=True, allow_sensitive=False, max_insert_bytes=123, max_edit_bytes=456)
    rebuilt = get_session(sess.session_id, token)
    assert rebuilt.root == tmp_path.resolve()
    assert rebuilt.allow_actions is True
    assert rebuilt.max_insert_bytes == 123
    assert rebuilt.max_edit_bytes == 456


def test_tampered_token_rejected(tmp_path):
    sess, token = create_session(tmp_path, actions=True, editor=True, allow_sensitive=False, max_insert_bytes=123, max_edit_bytes=456)
    bad = token[:-1] + ('A' if token[-1] != 'A' else 'B')
    try:
        get_session(sess.session_id, bad)
    except PermissionError:
        pass
    else:
        raise AssertionError('tampered token accepted')
