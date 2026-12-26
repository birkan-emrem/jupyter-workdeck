from __future__ import annotations

import os
import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path

from .constants import (
    MAX_DIFF_BYTES,
    MAX_EDIT_BYTES,
    MAX_INSERT_BYTES,
    MAX_PREVIEW_BYTES,
    MAX_TREE_ITEMS,
    PROTECTED_PARTS,
    PROTECTED_PREFIXES,
    SENSITIVE_FILENAMES,
    SENSITIVE_SUFFIXES,
    WINDOWS_RESERVED_NAMES,
)

SECRET_PATTERNS = [
    re.compile(r"(?i)(api[_-]?key|secret|token|password|passwd|client[_-]?secret|private[_-]?key)\s*[:=]\s*['\"]?[^\s'\"]+"),
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    re.compile(r"AKIA[0-9A-Z]{16}"),
    re.compile(r"AIza[0-9A-Za-z_\-]{20,}"),
    re.compile(r"ghp_[0-9A-Za-z]{30,}"),
    re.compile(r"github_pat_[0-9A-Za-z_]{40,}"),
    re.compile(r"xox[baprs]-[0-9A-Za-z\-]{20,}"),
    re.compile(r"sk-[A-Za-z0-9]{20,}"),
    re.compile(r"eyJ[A-Za-z0-9_\-]{20,}\.[A-Za-z0-9_\-]{20,}\.[A-Za-z0-9_\-]{10,}"),
    re.compile(r"(?i)OPENAI_API_KEY"),
]

READ_OPS = {
    'list', 'read', 'preview', 'properties', 'insert', 'snippet', 'session',
    'snapshot', 'backups', 'diff_backup', 'backup', 'trash_list', 'restore_source',
}
WRITE_OPS = {
    'edit', 'write', 'mkdir', 'touch', 'rename', 'delete', 'duplicate',
    'restore', 'restore_backup', 'restore_trash',
}
INTERNAL_READ_OPS = {'backup', 'trash_list', 'restore_source', 'session', 'snapshot'}
INTERNAL_WRITE_OPS = {'internal_backup', 'internal_trash', 'audit'}

class WorkdeckSecurityError(PermissionError):
    pass

@dataclass(frozen=True)
class SecurityContext:
    safe_root: Path
    # Deprecated compatibility field; Workdeck has one sandboxed behavior.
    mode: str = "sandbox"
    allow_actions: bool = False
    editor: bool = True
    allow_sensitive: bool = False
    max_insert_bytes: int = MAX_INSERT_BYTES
    max_edit_bytes: int = MAX_EDIT_BYTES
    max_preview_bytes: int = MAX_PREVIEW_BYTES
    max_diff_bytes: int = MAX_DIFF_BYTES
    max_tree_items: int = MAX_TREE_ITEMS
    follow_symlinks: bool = False
    hide_workdeck_internals: bool = True
    session_id: str = ""
    expires_at: float = 0.0
    token_version: int = 1
    audience: str = "legacy-desktop"
    scopes: frozenset[str] = frozenset()


def resolve_path(path: str | os.PathLike) -> Path:
    # Preserve the actual directory entry on filesystems where NFC and NFD differ.
    try:
        return Path(path).expanduser().resolve(strict=False)
    except (OSError, RuntimeError) as error:
        raise WorkdeckSecurityError('Cannot resolve this path.') from error


def resolve_existing_root(root: str | os.PathLike) -> Path:
    p = Path(root).expanduser().resolve(strict=True)
    if not p.is_dir():
        raise WorkdeckSecurityError('Workdeck root must be an existing directory.')
    return p


def is_inside(path: Path, root: Path) -> bool:
    try:
        path.relative_to(root)
        return True
    except ValueError:
        return False


def is_workdeck_internal(path: Path, root: Path) -> bool:
    try:
        rel = path.relative_to(root)
    except ValueError:
        return False
    return ".jupyter-workdeck" in rel.parts


def recovery_directory(root: Path, child: str = "") -> Path:
    """Create one private recovery directory at a time without following links."""
    path = root
    for part in (".jupyter-workdeck", child):
        if not part:
            continue
        if part not in {".jupyter-workdeck", "locks", "backups", "trash"}:
            raise WorkdeckSecurityError("Unexpected recovery directory.")
        path = path / part
        try:
            path.mkdir(mode=0o700, exist_ok=True)
            if path.is_symlink() or not path.is_dir():
                raise WorkdeckSecurityError("Expected a private recovery directory.")
            if os.name == "posix":
                fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
                try:
                    info = os.fstat(fd)
                    if info.st_uid != os.getuid():
                        raise WorkdeckSecurityError("Recovery directory has a different owner.")
                    if info.st_mode & 0o077:
                        os.fchmod(fd, 0o700)
                finally:
                    os.close(fd)
        except OSError as exc:
            raise WorkdeckSecurityError("Cannot use the private recovery directory.") from exc
    return path


def private_append_fd(path: Path) -> int:
    """Open an ordinary owner-only lock or log file, never a link or FIFO."""
    import stat

    flags = os.O_APPEND | os.O_CREAT | os.O_WRONLY
    flags |= getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    if path.is_symlink():
        raise WorkdeckSecurityError("Linked recovery files are disabled.")
    fd = os.open(path, flags, 0o600)
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
            raise WorkdeckSecurityError("Expected an ordinary private file.")
        if os.name == "posix":
            if info.st_uid != os.getuid():
                raise WorkdeckSecurityError("Recovery file has a different owner.")
            if info.st_mode & 0o077:
                os.fchmod(fd, 0o600)
        return fd
    except BaseException:
        os.close(fd)
        raise


def is_sensitive_path(path: Path) -> bool:
    parts = {p.lower() for p in path.parts}
    name = path.name.lower()
    if parts & {p.lower() for p in PROTECTED_PARTS}:
        return True
    if name in {n.lower() for n in SENSITIVE_FILENAMES}:
        return True
    if any(name.startswith(s.lower()) for s in SENSITIVE_SUFFIXES):
        return True
    if re.match(r"id_(rsa|dsa|ecdsa|ed25519)(\..*)?$", name):
        return True
    return False


def is_protected(path: Path) -> bool:
    if is_sensitive_path(path):
        return True
    for prefix in PROTECTED_PREFIXES:
        try:
            path.relative_to(prefix)
            return True
        except ValueError:
            pass
    return False


def _contains_parent_ref(raw: Path) -> bool:
    return any(part == '..' for part in raw.parts)


def _has_windows_reserved_name(path: Path) -> bool:
    for part in path.parts:
        stem = part.split('.', 1)[0].upper().rstrip(' .')
        if stem in WINDOWS_RESERVED_NAMES:
            return True
    return False


def _validate_raw_path(raw_path: str | os.PathLike) -> Path:
    raw = Path(raw_path).expanduser()
    raw_s = str(raw)
    if '\x00' in raw_s:
        raise WorkdeckSecurityError('Invalid path.')
    if _contains_parent_ref(raw):
        raise WorkdeckSecurityError('Parent-directory path traversal is blocked.')
    if _has_windows_reserved_name(raw):
        raise WorkdeckSecurityError('Windows reserved device names are blocked.')
    return raw


def _validate_symlink_policy(raw_target: Path, resolved_target: Path, root: Path, operation: str, ctx: SecurityContext) -> None:
    # For normal user operations, symlinks are allowed only if they resolve inside
    # the sandbox and are read-only. Write/delete/restore through symlinks is blocked.
    try:
        if raw_target.exists() or raw_target.is_symlink():
            if raw_target.is_symlink():
                if operation in WRITE_OPS:
                    raise WorkdeckSecurityError('Write/delete/restore operations on symlinks are blocked.')
                if not ctx.follow_symlinks:
                    # Resolve-to-inside is still required below; this keeps previews safe.
                    pass
    except OSError:
        raise WorkdeckSecurityError('Invalid or broken symlink blocked.')
    if operation in WRITE_OPS and raw_target.absolute() != resolved_target:
        raise WorkdeckSecurityError("Write operations through symbolic links are blocked.")
    if not is_inside(resolved_target, root):
        raise WorkdeckSecurityError('Workdeck is limited to the folder passed to workspace() and its subfolders.')


def authorize(path: str | os.PathLike, operation: str, ctx: SecurityContext) -> Path:
    raw = _validate_raw_path(path)
    root = resolve_existing_root(ctx.safe_root)
    # Use resolve(strict=False) to catch symlink escapes for existing parents while
    # still allowing creation of new filenames under an existing safe directory.
    target = resolve_path(raw)
    _validate_symlink_policy(raw, target, root, operation, ctx)
    if is_workdeck_internal(target, root) and operation not in INTERNAL_READ_OPS and operation not in INTERNAL_WRITE_OPS:
        raise WorkdeckSecurityError('Workdeck internal recovery files are hidden from normal file operations.')
    if is_sensitive_path(target) and not ctx.allow_sensitive:
        raise WorkdeckSecurityError(f'Sensitive path blocked: {target.name}')
    return target


def ensure_action_allowed(path: str | os.PathLike, operation: str, ctx: SecurityContext) -> Path:
    # Editing is an explicit capability separate from destructive file actions.
    # workspace(editor=True) may read/write supported editor files, while
    # create/rename/delete/duplicate still require actions=True.
    if operation in {'edit', 'write'}:
        if not ctx.editor:
            raise WorkdeckSecurityError('Editor/write operations are disabled for this Workdeck output. Use workspace(editor=True).')
        return authorize(path, operation, ctx)
    if not ctx.allow_actions:
        raise WorkdeckSecurityError('Write actions are disabled for this Workdeck output. Use workspace(actions=True).')
    return authorize(path, operation, ctx)


def validate_filename(name: str) -> str:
    if not isinstance(name, str):
        raise WorkdeckSecurityError('Invalid filename.')
    original = unicodedata.normalize('NFC', name)
    if original != original.strip():
        raise WorkdeckSecurityError('Filenames with leading or trailing whitespace are blocked for cross-platform safety.')
    name = original.strip()
    if not name or name in {'.', '..'}:
        raise WorkdeckSecurityError('Invalid filename.')
    if '/' in name or '\\' in name or '\x00' in name:
        raise WorkdeckSecurityError('Filename must not contain path separators.')
    if name.endswith(' ') or name.endswith('.'):
        raise WorkdeckSecurityError('Filenames ending in spaces or dots are blocked for cross-platform safety.')
    stem = name.split('.', 1)[0].upper()
    if stem in WINDOWS_RESERVED_NAMES:
        raise WorkdeckSecurityError('Windows reserved device names are blocked.')
    if len(name.encode('utf-8')) > 255:
        raise WorkdeckSecurityError('Filename is too long.')
    return name


def safe_relative_path(value: str, *, field: str = 'path') -> Path:
    if not isinstance(value, str) or not value:
        raise WorkdeckSecurityError(f'Invalid {field}.')
    p = Path(value)
    if p.is_absolute() or any(part in {'', '.', '..'} for part in p.parts):
        raise WorkdeckSecurityError(f'Invalid {field}.')
    if '\x00' in value or _has_windows_reserved_name(p):
        raise WorkdeckSecurityError(f'Invalid {field}.')
    return p


def looks_binary(data: bytes) -> bool:
    return b'\x00' in data[:4096]


def detect_secrets(text: str) -> list[str]:
    hits = []
    for pat in SECRET_PATTERNS:
        m = pat.search(text)
        if m:
            hits.append(m.group(0)[:80])
    return hits


def check_insert_file(path: Path, ctx: SecurityContext) -> None:
    p = authorize(path, 'insert', ctx)
    size = p.stat().st_size
    if size > ctx.max_insert_bytes:
        raise WorkdeckSecurityError(f'File too large to insert directly ({size} bytes).')
    data = p.read_bytes()[: min(size, ctx.max_insert_bytes)]
    if looks_binary(data):
        raise WorkdeckSecurityError('Binary-looking file blocked from direct cell insertion.')
    text = data.decode('utf-8', errors='replace')
    if detect_secrets(text):
        raise WorkdeckSecurityError('Possible secret detected. Direct insertion blocked.')


def check_edit_file(path: Path, ctx: SecurityContext) -> None:
    p = ensure_action_allowed(path, 'edit', ctx)
    size = p.stat().st_size if p.exists() else 0
    if size > ctx.max_edit_bytes:
        raise WorkdeckSecurityError(f'File too large to edit ({size} bytes).')
