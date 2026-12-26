from __future__ import annotations

import base64
import hashlib
import hmac
import json
import logging
import math
import os
import secrets
import stat
import time
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

from .constants import JUPYTER_WORKDECK_STATE_DIR, MAX_EDIT_BYTES, MAX_INSERT_BYTES
from .gui_runtime.locking import FileOperationLock
from .gui_runtime.state import save_json_state

# IMPORTANT:
# workspace() runs in the kernel process, while the Workdeck server extension
# runs in the Jupyter Server process. A pure in-memory secret/session registry
# does not work across those two processes. Therefore the capability token is
# stateless and signed with a per-user secret stored on disk with 0600 perms.
# The server reconstructs the session only from the verified signed payload.
_SECRET_PATH = JUPYTER_WORKDECK_STATE_DIR / "capability_secret"
_REVOCATIONS_PATH = JUPYTER_WORKDECK_STATE_DIR / "revoked_sessions.json"
_REVOCATIONS_LOCK = FileOperationLock(JUPYTER_WORKDECK_STATE_DIR / "revoked_sessions.lock")
_LOGGER = logging.getLogger(__name__)
_MIN_SECRET_BYTES = 32
_SECRET_CREATE_WAIT_SECONDS = 1.0
_DEFAULT_TOKEN_TTL_SECONDS = 2 * 60 * 60
_MAX_TOKEN_TTL_SECONDS = 8 * 60 * 60
_TOKEN_VERSION = 2

FILES_READ_SCOPE = "files.read"
FILES_EDIT_SCOPE = "files.edit"
FILES_ACTIONS_SCOPE = "files.actions"
SESSION_CLOSE_SCOPE = "session.close"
TERMINAL_SCOPES = frozenset(
    {
        "terminal.start",
        "terminal.read",
        "terminal.input",
        "terminal.resize",
        "terminal.status",
        "terminal.reset",
        "terminal.stop",
    }
)


def _read_private_file(path: Path, limit: int) -> bytes:
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    fd = os.open(path, flags)
    try:
        info = os.fstat(fd)
        if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1
                or (hasattr(os, "getuid") and info.st_uid != os.getuid())):
            raise PermissionError("Workdeck requires an account-owned, regular state file.")
        if info.st_mode & 0o077 and hasattr(os, "fchmod"):
            os.fchmod(fd, 0o600)
        with os.fdopen(fd, "rb", closefd=False) as handle:
            data = handle.read(limit + 1)
        if len(data) > limit:
            raise PermissionError("Workdeck state file exceeds its size limit.")
        return data
    finally:
        os.close(fd)


def _read_valid_secret(path: Path) -> bytes:
    data = _read_private_file(path, 4096)
    if len(data) < _MIN_SECRET_BYTES:
        raise RuntimeError(f"Workdeck capability secret is invalid: {path}")
    return data


def _wait_for_valid_secret(path: Path) -> bytes:
    """Wait briefly for a concurrently created capability secret to settle."""

    deadline = time.monotonic() + _SECRET_CREATE_WAIT_SECONDS
    while True:
        try:
            return _read_valid_secret(path)
        except (FileNotFoundError, RuntimeError):
            if time.monotonic() >= deadline:
                return _read_valid_secret(path)
            time.sleep(0.01)


def _load_secret() -> bytes:
    _SECRET_PATH.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    try:
        os.chmod(_SECRET_PATH.parent, 0o700)
    except OSError:
        _LOGGER.warning(
            "Unable to enforce 0700 permissions on the Workdeck state directory.",
            exc_info=True,
        )

    try:
        return _read_valid_secret(_SECRET_PATH)
    except FileNotFoundError:
        pass
    except RuntimeError:
        # Another Workdeck process may have created the file but not finished
        # flushing the secret yet. Wait for that writer rather than treating a
        # transient zero-length/partial file as permanent corruption.
        return _wait_for_valid_secret(_SECRET_PATH)

    data = secrets.token_bytes(_MIN_SECRET_BYTES)
    try:
        fd = os.open(str(_SECRET_PATH), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        # The kernel and Jupyter Server can initialize concurrently. O_EXCL
        # prevents replacement, but the winning process may still be flushing
        # the newly created file. Retry briefly, then validate it normally.
        return _wait_for_valid_secret(_SECRET_PATH)

    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        try:
            dir_fd = os.open(str(_SECRET_PATH.parent), os.O_RDONLY)
            try:
                os.fsync(dir_fd)
            finally:
                os.close(dir_fd)
        except OSError:
            _LOGGER.debug("Unable to fsync the Workdeck state directory.", exc_info=True)
    except Exception:
        try:
            _SECRET_PATH.unlink()
        except OSError:
            _LOGGER.debug(
                "Unable to remove an incomplete Workdeck capability secret.",
                exc_info=True,
            )
        raise
    return data


_SECRET = _load_secret()


@dataclass(frozen=True)
class WorkdeckSession:
    session_id: str
    root: Path
    allow_actions: bool = False
    editor: bool = True
    allow_sensitive: bool = False
    max_insert_bytes: int = MAX_INSERT_BYTES
    max_edit_bytes: int = MAX_EDIT_BYTES
    created_at: float = 0.0
    expires_at: float = 0.0
    token_version: int = _TOKEN_VERSION
    audience: str = "desktop"
    scopes: frozenset[str] = frozenset()


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode("ascii").rstrip("=")


def _unb64(data: str) -> bytes:
    return base64.urlsafe_b64decode(data + "=" * (-len(data) % 4))


def sign_payload(payload: dict) -> str:
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    sig = hmac.new(_SECRET, raw, hashlib.sha256).digest()
    return _b64(raw) + "." + _b64(sig)


def _default_scopes(*, audience: str, actions: bool, editor: bool) -> frozenset[str]:
    audience = str(audience or "desktop").strip().lower()
    if audience == "terminal":
        return frozenset({*TERMINAL_SCOPES, SESSION_CLOSE_SCOPE})
    scopes = {FILES_READ_SCOPE, SESSION_CLOSE_SCOPE}
    if editor:
        scopes.add(FILES_EDIT_SCOPE)
    if actions:
        scopes.add(FILES_ACTIONS_SCOPE)
    return frozenset(scopes)


def _normalize_scopes(scopes: Iterable[str]) -> frozenset[str]:
    return frozenset(str(scope).strip() for scope in scopes if str(scope).strip())


def _load_revocations_locked(now: float) -> tuple[dict[str, float], bool]:
    try:
        data = _read_private_file(_REVOCATIONS_PATH, 8 * 1024 * 1024)
    except FileNotFoundError:
        return {}, False
    except OSError as exc:
        raise PermissionError("Cannot read Workdeck session revocations.") from exc
    # Corrupt state must never silently reactivate revoked capabilities.
    try:
        raw = json.loads(data)
        if not isinstance(raw, dict):
            raise ValueError
        revoked = raw.get("revoked", raw)
        if not isinstance(revoked, dict) or raw.get("schema_version", 1) != 1:
            raise ValueError
        entries = {}
        for sid, value in revoked.items():
            if not sid or isinstance(value, bool):
                raise ValueError
            expiry = float(value)
            if not math.isfinite(expiry) or expiry <= 0:
                raise ValueError
            entries[sid] = expiry
    except (ValueError, TypeError, RecursionError, OverflowError) as exc:
        raise PermissionError("Invalid Workdeck session revocation record.") from exc
    result: dict[str, float] = {}
    changed = False
    for sid, expiry in entries.items():
        if expiry > now:
            result[str(sid)] = expiry
        else:
            changed = True
    if len(result) != len(revoked):
        changed = True
    return result, changed


def _save_revocations_locked(revoked: dict[str, float]) -> None:
    if revoked:
        save_json_state(
            _REVOCATIONS_PATH,
            {"schema_version": 1, "revoked": revoked, "updated_at": time.time()},
        )
    else:
        try:
            _REVOCATIONS_PATH.unlink()
        except FileNotFoundError:
            pass


def _prune_revocations(now: float | None = None) -> dict[str, float]:
    now = time.time() if now is None else float(now)
    with _REVOCATIONS_LOCK.held():
        revoked, changed = _load_revocations_locked(now)
        if changed:
            _save_revocations_locked(revoked)
        return revoked


def revoke_session(session_id: str, expires_at: float | None = None) -> None:
    now = time.time()
    with _REVOCATIONS_LOCK.held():
        revoked, _changed = _load_revocations_locked(now)
        revoked[str(session_id)] = float(expires_at or (now + _MAX_TOKEN_TTL_SECONDS))
        _save_revocations_locked(revoked)


def check_active_session(session_id: str, expires_at: float) -> None:
    """Recheck a previously authenticated, long-lived connection."""
    now = time.time()
    if expires_at <= now or session_id in _prune_revocations(now):
        raise PermissionError("Workdeck authorization has expired or was revoked.")


def verify_token(token: str) -> dict:
    try:
        raw_b64, sig_b64 = token.split(".", 1)
        raw = _unb64(raw_b64)
        sig = _unb64(sig_b64)
    except Exception as exc:
        raise PermissionError("Invalid Workdeck token.") from exc
    expected = hmac.new(_SECRET, raw, hashlib.sha256).digest()
    # Both segments must use canonical base64url. Otherwise alternate textual
    # tokens can decode to the same signed bytes and confuse logs or deny lists.
    if raw_b64 != _b64(raw) or sig_b64 != _b64(sig):
        raise PermissionError("Invalid Workdeck token encoding.")
    if not hmac.compare_digest(sig, expected):
        raise PermissionError("Invalid Workdeck token signature.")
    try:
        payload = json.loads(raw.decode("utf-8"))
    except Exception as exc:
        raise PermissionError("Invalid Workdeck token payload.") from exc
    if not isinstance(payload, dict):
        raise PermissionError("Invalid Workdeck token payload.")
    now = time.time()
    if float(payload.get("exp", 0)) < now:
        raise PermissionError("Expired Workdeck token.")
    if str(payload.get("sid", "")) in _prune_revocations(now):
        raise PermissionError("Revoked Workdeck token.")
    version = int(payload.get("ver", 1) or 1)
    if version not in {1, _TOKEN_VERSION}:
        raise PermissionError("Unsupported Workdeck token version.")
    if version >= 2:
        if str(payload.get("iss") or "") != "jupyter-workdeck":
            raise PermissionError("Invalid Workdeck token issuer.")
        audience = str(payload.get("aud") or "").strip()
        scopes = payload.get("scopes")
        if audience not in {"desktop", "terminal"} or not isinstance(scopes, list):
            raise PermissionError("Invalid Workdeck capability metadata.")
    return payload


def create_session(
    root: Path,
    *,
    actions: bool,
    editor: bool,
    allow_sensitive: bool,
    max_insert_bytes: int,
    max_edit_bytes: int,
    ttl_seconds: int | None = None,
    audience: str = "desktop",
    scopes: Iterable[str] | None = None,
) -> tuple[WorkdeckSession, str]:
    now = time.time()
    if ttl_seconds is None:
        try:
            ttl_seconds = int(
                os.environ.get(
                    "JUPYTER_WORKDECK_TOKEN_TTL_SECONDS", _DEFAULT_TOKEN_TTL_SECONDS
                )
            )
        except ValueError:
            ttl_seconds = _DEFAULT_TOKEN_TTL_SECONDS
    ttl_seconds = max(60, min(int(ttl_seconds), _MAX_TOKEN_TTL_SECONDS))
    sid = secrets.token_urlsafe(24)
    root = root.expanduser().resolve()
    audience = str(audience or "desktop").strip().lower()
    if audience not in {"desktop", "terminal"}:
        raise ValueError("Workdeck capability audience must be 'desktop' or 'terminal'.")
    granted_scopes = (
        _default_scopes(audience=audience, actions=bool(actions), editor=bool(editor))
        if scopes is None
        else _normalize_scopes(scopes)
    )
    sess = WorkdeckSession(
        session_id=sid,
        root=root,
        allow_actions=bool(actions),
        editor=bool(editor),
        allow_sensitive=bool(allow_sensitive),
        max_insert_bytes=int(max_insert_bytes),
        max_edit_bytes=int(max_edit_bytes),
        created_at=now,
        expires_at=now + ttl_seconds,
        token_version=_TOKEN_VERSION,
        audience=audience,
        scopes=granted_scopes,
    )
    token = sign_payload(
        {
            "ver": _TOKEN_VERSION,
            "iss": "jupyter-workdeck",
            "aud": audience,
            "scopes": sorted(granted_scopes),
            "sid": sid,
            "root": str(root),
            "actions": bool(actions),
            "editor": bool(editor),
            "allow_sensitive": bool(allow_sensitive),
            "max_insert_bytes": int(max_insert_bytes),
            "max_edit_bytes": int(max_edit_bytes),
            "iat": now,
            "exp": sess.expires_at,
            "nonce": secrets.token_urlsafe(12),
        }
    )
    return sess, token


def get_session(session_id: str, token: str) -> WorkdeckSession:
    payload = verify_token(token)
    if payload.get("sid") != session_id:
        raise PermissionError("Workdeck token does not match this session.")
    root = Path(str(payload["root"])).expanduser().resolve()
    version = int(payload.get("ver", 1) or 1)
    actions = bool(payload.get("actions", False))
    editor = bool(payload.get("editor", True))
    if version >= 2:
        audience = str(payload.get("aud") or "")
        scopes = _normalize_scopes(payload.get("scopes") or [])
    else:
        # Legacy tokens had no signed audience. Treat them as Desktop-only so a
        # writable Desktop token cannot be reused to start a shell.
        audience = "legacy-desktop"
        scopes = _default_scopes(audience="desktop", actions=actions, editor=editor)
    return WorkdeckSession(
        session_id=session_id,
        root=root,
        allow_actions=actions,
        editor=editor,
        allow_sensitive=bool(payload.get("allow_sensitive", False)),
        max_insert_bytes=int(payload.get("max_insert_bytes", MAX_INSERT_BYTES)),
        max_edit_bytes=int(payload.get("max_edit_bytes", MAX_EDIT_BYTES)),
        created_at=float(payload.get("iat", 0)),
        expires_at=float(payload.get("exp", 0)),
        token_version=version,
        audience=audience,
        scopes=scopes,
    )
