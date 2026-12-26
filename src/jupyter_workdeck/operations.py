from __future__ import annotations

import hashlib
import json
import mimetypes
import os
import shutil
import stat as statmod
import time
import uuid
from pathlib import Path

from ._storage import atomic_write_json as _atomic_write_json
from .audit import audit
from .locks import file_lock
from .security import (
    SecurityContext,
    WorkdeckSecurityError,
    authorize,
    check_edit_file,
    ensure_action_allowed,
    recovery_directory,
    safe_relative_path,
    validate_filename,
)
from .transfers import copy_new, move_new

REVISION_PREFIX = "wdrev1"


def _file_revision(path: Path) -> str | None:
    """Return an opaque, JSON-safe content revision token.

    Nanosecond mtimes cannot be represented exactly by JavaScript numbers.
    Workdeck therefore sends a string token based on file size and SHA-256 and
    treats it as opaque in the frontend. Metadata-only timestamp changes do not
    create false edit conflicts.
    """
    if not path.exists() or not path.is_file():
        return None
    st = path.stat()
    digest = hashlib.sha256()
    with path.open('rb') as fh:
        for chunk in iter(lambda: fh.read(65536), b''):
            digest.update(chunk)
    return f"{REVISION_PREFIX}:{int(st.st_size)}:{digest.hexdigest()}"


def _legacy_revision_token(value: object) -> str | None:
    """Normalize a revision mapping without trusting rounded mtime_ns."""
    if isinstance(value, str):
        return value
    if isinstance(value, dict):
        try:
            return f"{REVISION_PREFIX}:{int(value['size'])}:{str(value['sha256'])}"
        except (KeyError, TypeError, ValueError):
            return None
    return None


def _revision_conflict(path: Path, expected_revision: object | None, expected_mtime: float | None) -> bool:
    if not path.exists():
        return expected_revision is not None
    if expected_revision is not None:
        expected_token = _legacy_revision_token(expected_revision)
        return expected_token is None or _file_revision(path) != expected_token
    if expected_mtime is None:
        return False
    # ``expected_mtime`` is the legacy floating-point token returned by
    # ``stat().st_mtime``. Converting that float back to nanoseconds invents
    # precision that the token no longer carries and can create false
    # conflicts (tens of nanoseconds on common filesystems). Compare the same
    # floating-point representation instead. New clients use the stronger
    # revision token above.
    return path.stat().st_mtime != float(expected_mtime)


def read_for_editor(path: str | Path, ctx: SecurityContext) -> dict:
    p = authorize(path, 'read', ctx)
    check_edit_file(p, ctx)
    # Content and revision must describe the same bytes even if a different
    # program atomically replaces the path during the read.
    with p.open('rb') as stream:
        raw = stream.read(ctx.max_edit_bytes + 1)
        st = os.fstat(stream.fileno())
        mtime = st.st_mtime
    if len(raw) > ctx.max_edit_bytes:
        raise WorkdeckSecurityError('File exceeds the editor size limit.')
    text = raw.decode('utf-8')
    revision = f'{REVISION_PREFIX}:{len(raw)}:{hashlib.sha256(raw).hexdigest()}'
    return {'path': str(p), 'content': text.replace('\r\n', '\n'), 'mtime': mtime, 'revision': revision, 'stamp': f'{st.st_ino}:{st.st_size}:{st.st_mtime_ns}'}


def _backup_index_path(ctx: SecurityContext) -> Path:
    backup_dir = recovery_directory(ctx.safe_root, 'backups')
    return backup_dir / '.jupyter-workdeck-backup-index.json'


def _read_recovery_index(index_path: Path) -> list[dict]:
    """Only an absent index is empty. Never replace an unreadable history."""
    try:
        if index_path.is_symlink() or (index_path.exists() and not index_path.is_file()):
            raise WorkdeckSecurityError("Invalid recovery index file.")
        text = index_path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return []
    try:
        data = json.loads(text)
    except ValueError as exc:
        raise WorkdeckSecurityError(
            f"Damaged recovery index {index_path.name}. The existing history was preserved."
        ) from exc
    if not isinstance(data, list) or not all(isinstance(item, dict) for item in data):
        raise WorkdeckSecurityError(
            f"Invalid recovery index {index_path.name}. The existing history was preserved."
        )
    return data


def _read_backup_index(ctx: SecurityContext) -> list[dict]:
    return _read_recovery_index(_backup_index_path(ctx))


def _write_backup_index(ctx: SecurityContext, entries: list[dict]) -> None:
    index_path = _backup_index_path(ctx)
    _atomic_write_json(index_path, entries[-1000:])


def _rel_to_root(p: Path, ctx: SecurityContext) -> str:
    try:
        return str(p.resolve(strict=False).relative_to(ctx.safe_root.resolve(strict=True)))
    except ValueError:
        return p.name


def _sha256(path: Path, limit: int | None = None) -> str:
    h = hashlib.sha256()
    read = 0
    with path.open('rb') as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b''):
            if limit is not None and read + len(chunk) > limit:
                chunk = chunk[: max(0, limit - read)]
            if not chunk:
                break
            h.update(chunk)
            read += len(chunk)
            if limit is not None and read >= limit:
                break
    return h.hexdigest()


def _safe_index_entry_path(entry: dict, key: str, ctx: SecurityContext, *, operation: str) -> Path:
    rel = safe_relative_path(str(entry.get(key, '')), field=key)
    folder = {"backup_path": "backups", "trashed_path": "trash"}[key]
    target = ctx.safe_root / rel
    if (target.parent != recovery_directory(ctx.safe_root, folder)
            or target.name.startswith(".jupyter-workdeck-") or target.is_symlink()):
        raise WorkdeckSecurityError("Recovery item does not belong to this index.")
    if key == "backup_path" and target.exists() and not target.is_file():
        raise WorkdeckSecurityError("Expected an ordinary backup file.")
    return authorize(target, operation, ctx)


def _record_backup_entry(original: Path, backup: Path, ctx: SecurityContext) -> str:
    backup_id = uuid.uuid4().hex
    entries = _read_backup_index(ctx)
    entries.append({
        'id': backup_id,
        'name': original.name,
        'original_path': _rel_to_root(original, ctx),
        'original_mode': original.stat().st_mode & 0o777,
        'saved_ns': time.time_ns(),
        'backup_path': _rel_to_root(backup, ctx),
        'created_at': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
        'size': backup.stat().st_size if backup.exists() else 0,
        'mtime': backup.stat().st_mtime if backup.exists() else None,
        'sha256': _sha256(backup) if backup.exists() and backup.is_file() else '',
    })
    _write_backup_index(ctx, entries)
    return backup_id


def _legacy_backup_entries(path: Path, ctx: SecurityContext) -> list[dict]:
    """Return old pre-index backups that match the selected file name."""
    backup_dir = recovery_directory(ctx.safe_root, 'backups')
    if not backup_dir.exists():
        return []
    out = []
    indexed = {row.get('backup_path') for row in _read_backup_index(ctx)}
    for b in backup_dir.iterdir():
        if (b.is_symlink() or not b.is_file() or not b.name.startswith(path.name + '.') or not b.name.endswith('.bak')
                or b.name.startswith('wd1-') or _rel_to_root(b, ctx) in indexed):
            continue
        out.append({
            'id': 'legacy:' + b.name,
            'name': path.name,
            'original_path': _rel_to_root(path, ctx),
            'backup_path': _rel_to_root(b, ctx),
            'created_at': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(b.stat().st_mtime)),
            'size': b.stat().st_size,
            'mtime': b.stat().st_mtime,
            'legacy': True,
        })
    return out


def list_backups(path: str | Path, ctx: SecurityContext) -> dict:
    p = authorize(path, 'read', ctx)
    if p.is_dir():
        raise RuntimeError('Backup history is only available for files.')
    rel = _rel_to_root(p, ctx)
    entries = []
    for entry in _read_backup_index(ctx):
        try:
            if entry.get('original_path') == rel:
                # Validate metadata before displaying it. Tampered absolute or ../ paths are ignored.
                _safe_index_entry_path(entry, 'backup_path', ctx, operation='backup')
                safe_relative_path(str(entry.get('original_path', '')), field='original_path')
                entries.append(entry)
        except Exception:
            continue
    seen_ids = {x.get('id') for x in entries}
    seen_paths = {x.get('backup_path') for x in entries}
    entries.extend([
        e for e in _legacy_backup_entries(p, ctx)
        if e.get('id') not in seen_ids and e.get('backup_path') not in seen_paths
    ])
    entries = sorted(entries, key=lambda e: e.get('saved_ns') or (e.get('mtime') or 0) * 1e9, reverse=True)
    return {'ok': True, 'path': str(p), 'entries': entries}


def _backup_by_id(backup_id: str, ctx: SecurityContext) -> tuple[dict, Path]:
    if not backup_id:
        raise WorkdeckSecurityError('Missing backup id.')
    entries = _read_backup_index(ctx)
    if backup_id.startswith('legacy:'):
        backup_name = validate_filename(backup_id.split(':', 1)[1])
        candidate = (recovery_directory(ctx.safe_root, 'backups') / backup_name)
        if candidate.is_symlink() or not candidate.is_file() or not candidate.name.endswith(".bak"):
            raise WorkdeckSecurityError("Invalid backup file.")
        b = authorize(candidate, 'backup', ctx)
        if not b.exists():
            raise FileNotFoundError(str(b))
        return {'id': backup_id, 'backup_path': _rel_to_root(b, ctx), 'name': b.name}, b
    match = next((entry for entry in entries if entry.get('id') == backup_id), None)
    if not match:
        raise FileNotFoundError(f'Backup entry not found: {backup_id}')
    b = _safe_index_entry_path(match, 'backup_path', ctx, operation='backup')
    if not b.exists():
        raise FileNotFoundError(str(b))
    digest = match.get('sha256')
    if digest and b.is_file() and _sha256(b) != digest:
        raise WorkdeckSecurityError('Backup checksum validation failed.')
    return match, b


def _unified_diff(old_text: str, new_text: str, fromfile: str, tofile: str, max_lines: int = 800) -> str:
    import difflib
    lines = list(difflib.unified_diff(
        old_text.splitlines(),
        new_text.splitlines(),
        fromfile=fromfile,
        tofile=tofile,
        lineterm='',
        n=3,
    ))
    truncated = len(lines) > max_lines
    if truncated:
        lines = lines[:max_lines] + [f'... diff truncated after {max_lines} lines ...']
    if old_text.endswith('\n') != new_text.endswith('\n'):
        lines.append('+ Final newline added' if new_text.endswith('\n') else '- Final newline removed')
    return '\n'.join(lines)


def diff_backup(path: str | Path, ctx: SecurityContext, backup_id: str | None = None) -> dict:
    p = authorize(path, 'read', ctx)
    entries = list_backups(p, ctx)['entries']
    if not entries:
        return {'ok': True, 'path': str(p), 'backup': None, 'diff': '', 'message': 'No backups found for this file.'}
    entry = entries[0] if not backup_id else next((e for e in entries if e.get('id') == backup_id), None)
    if not entry:
        raise FileNotFoundError(f'Backup entry not found for this file: {backup_id}')
    _, backup_path = _backup_by_id(entry['id'], ctx)
    if backup_path.stat().st_size > ctx.max_diff_bytes or (p.exists() and p.stat().st_size > ctx.max_diff_bytes):
        raise WorkdeckSecurityError('File too large to diff safely.')
    old = backup_path.read_text(encoding='utf-8', errors='replace')
    new = p.read_text(encoding='utf-8', errors='replace') if p.exists() else ''
    return {
        'ok': True,
        'path': str(p),
        'backup': entry,
        'diff': _unified_diff(old, new, 'backup/' + entry.get('name', p.name), 'current/' + p.name),
    }


def _make_backup(p: Path, ctx: SecurityContext, *, before_restore: bool = False) -> Path:
    index = _backup_index_path(ctx)
    tag = '.pre-restore' if before_restore else ''
    backup = index.parent / f'wd1-{uuid.uuid4().hex}{tag}.bak'
    fd = os.open(backup, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    try:
        with os.fdopen(fd, 'wb') as dst, p.open('rb') as src:
            shutil.copyfileobj(src, dst)
            dst.flush()
            os.fsync(dst.fileno())
        with file_lock(ctx, index):
            _record_backup_entry(p, backup, ctx)
    except Exception:
        backup.unlink(missing_ok=True)
        raise
    return backup


def restore_backup(path: str | Path, ctx: SecurityContext, backup_id: str, new_name: str | None = None) -> dict:
    p = ensure_action_allowed(path, 'restore_backup', ctx)
    entry, backup_path = _backup_by_id(backup_id, ctx)
    if backup_id.startswith("legacy:"):
        if not any(row["id"] == backup_id for row in _legacy_backup_entries(p, ctx)):
            raise WorkdeckSecurityError("Backup belongs to a different file.")
    elif entry.get("original_path") != _rel_to_root(p, ctx):
        raise WorkdeckSecurityError("Backup belongs to a different file.")
    target = p if not new_name else ensure_action_allowed(p.parent / validate_filename(new_name), 'restore_backup', ctx)
    with file_lock(ctx, target):
        if new_name and target != p and target.exists():
            raise FileExistsError("Choose an unused name for the restored copy.")
        if target.is_symlink():
            raise WorkdeckSecurityError('Restoring over symlinks is blocked.')
        if backup_path.is_symlink():
            raise WorkdeckSecurityError('Restoring from symlinked backups is blocked.')
        if target.exists() and target.is_dir():
            raise RuntimeError('Cannot restore a backup into a directory.')
        if target.exists() and target.is_file():
            _make_backup(target, ctx, before_restore=True)
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp = target.with_name(f'.wd-restore-{uuid.uuid4().hex}.tmp')
        try:
            fd = os.open(str(tmp), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(fd, 'wb') as out, backup_path.open('rb') as src:
                shutil.copyfileobj(src, out)
                out.flush()
                os.fsync(out.fileno())
            mode = int(entry.get('original_mode', target.stat().st_mode if target.exists() else 0o600))
            tmp.chmod(mode & 0o777)
            os.replace(tmp, target)
        finally:
            tmp.unlink(missing_ok=True)
        try:
            dir_fd = os.open(str(target.parent), os.O_DIRECTORY)
            try:
                os.fsync(dir_fd)
            finally:
                os.close(dir_fd)
        except Exception:
            pass
        audit(ctx.safe_root, 'restore_backup', target, backup_id=backup_id, backup_path=_rel_to_root(backup_path, ctx))
        return {'ok': True, 'path': str(target), 'backup_id': backup_id, 'restored_from': str(backup_path), 'mtime': target.stat().st_mtime}

def _trash_index_path(ctx: SecurityContext) -> Path:
    trash = recovery_directory(ctx.safe_root, 'trash')
    return trash / '.jupyter-workdeck-trash-index.json'


def _read_trash_index(ctx: SecurityContext) -> list[dict]:
    return _read_recovery_index(_trash_index_path(ctx))


def _write_trash_index(ctx: SecurityContext, entries: list[dict]) -> None:
    index_path = _trash_index_path(ctx)
    _atomic_write_json(index_path, entries)


def _record_trash_entry(original: Path, trashed_to: Path, ctx: SecurityContext) -> str:
    entries = _read_trash_index(ctx)
    trash_id = uuid.uuid4().hex
    try:
        original_rel = str(original.resolve().relative_to(ctx.safe_root.resolve()))
    except ValueError:
        original_rel = original.name
    try:
        trash_rel = str(trashed_to.resolve().relative_to(ctx.safe_root.resolve()))
    except ValueError:
        trash_rel = str(trashed_to)
    entries.append({
        'id': trash_id,
        'name': original.name,
        'original_path': original_rel,
        'trashed_path': trash_rel,
        'deleted_at': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
        'is_dir': trashed_to.is_dir(),
        'sha256': _sha256(trashed_to) if trashed_to.exists() and trashed_to.is_file() else '',
    })
    _write_trash_index(ctx, entries)
    return trash_id


def list_trash(ctx: SecurityContext) -> dict:
    entries = []
    for entry in _read_trash_index(ctx):
        try:
            trashed_path = _safe_index_entry_path(entry, 'trashed_path', ctx, operation='restore_source')
            safe_relative_path(str(entry.get('original_path', '')), field='original_path')
        except Exception:
            continue
        if trashed_path.exists():
            item = dict(entry)
            item['path'] = str(trashed_path)
            entries.append(item)
    return {'ok': True, 'entries': entries}


def restore_from_trash(trash_id: str, ctx: SecurityContext, new_name: str | None = None) -> dict:
    with file_lock(ctx, _trash_index_path(ctx)):
        return _restore_locked(trash_id, ctx, new_name)


def _restore_locked(trash_id: str, ctx: SecurityContext, new_name: str | None = None) -> dict:
    """Restore a soft-deleted item from .jupyter-workdeck/trash."""
    if not trash_id:
        raise WorkdeckSecurityError('Missing trash id.')
    entries = _read_trash_index(ctx)
    match = next((entry for entry in entries if entry.get('id') == trash_id), None)
    if not match:
        raise FileNotFoundError(f'Trash entry not found: {trash_id}')
    src = _safe_index_entry_path(match, 'trashed_path', ctx, operation='restore_source')
    if not src.exists():
        raise FileNotFoundError(str(src))
    digest = match.get('sha256')
    if digest and src.is_file() and _sha256(src) != digest:
        raise WorkdeckSecurityError('Trash checksum validation failed.')
    original_rel = safe_relative_path(str(match.get('original_path', '')), field='original_path')
    dest = ctx.safe_root / original_rel
    if new_name is not None:
        dest = dest.parent / validate_filename(new_name)
    dest = ensure_action_allowed(dest, 'restore_trash', ctx)
    with file_lock(ctx, dest):
        if dest.exists():
            raise FileExistsError(f'Restore destination already exists: {dest}')
        dest.parent.mkdir(parents=True, exist_ok=True)
        if dest.is_symlink():
            raise WorkdeckSecurityError('Restoring over symlinks is blocked.')
        move_new(src, dest)
        remaining = [entry for entry in entries if entry.get('id') != trash_id]
        try:
            _write_trash_index(ctx, remaining)
        except Exception:
            if not src.exists() and dest.exists():
                move_new(dest, src)
            raise
        audit(ctx.safe_root, 'restore', dest, old=_rel_to_root(src, ctx), trash_id=trash_id)
        return {'ok': True, 'path': str(dest), 'restored_from': str(src), 'trash_id': trash_id}


def preview_save_diff(path: str | Path, content: str, ctx: SecurityContext, expected_mtime: float | None = None, expected_revision: object | None = None) -> dict:
    """Return a non-mutating diff between the on-disk file and proposed editor content.

    This powers the optional Review changes companion. It deliberately does not
    create backups or write temporary files.
    """
    p = authorize(path, 'read', ctx)
    check_edit_file(p, ctx)
    if len(content.encode('utf-8')) > ctx.max_edit_bytes:
        raise RuntimeError('Content exceeds edit size limit.')
    if p.exists() and p.is_dir():
        raise RuntimeError('Cannot review-save a directory.')
    disk_mtime = p.stat().st_mtime if p.exists() else None
    conflict = _revision_conflict(p, expected_revision, expected_mtime)
    old = p.read_text(encoding='utf-8', errors='replace') if p.exists() else ''
    diff = _unified_diff(old, content, 'disk/' + p.name, 'draft/' + p.name)
    return {
        'ok': True,
        'path': str(p),
        'name': p.name,
        'diff': diff,
        'has_changes': old != content,
        'conflict': conflict,
        'disk_mtime': disk_mtime,
        'expected_mtime': expected_mtime,
        'disk_revision': _file_revision(p),
        'expected_revision': expected_revision,
        'message': 'File changed on disk since it was opened.' if conflict else '',
        'content_bytes': len(content.encode('utf-8')),
    }

def atomic_write(path: str | Path, content: str, ctx: SecurityContext, expected_mtime: float | None = None, expected_revision: object | None = None) -> dict:
    p = ensure_action_allowed(path, 'write', ctx)
    content_bytes = len(content.encode('utf-8'))
    if content_bytes > ctx.max_edit_bytes:
        raise RuntimeError('Content exceeds edit size limit.')
    with file_lock(ctx, p):
        if _revision_conflict(p, expected_revision, expected_mtime):
            raise RuntimeError('File changed on disk. Reload before saving or save as a copy.')
        if p.exists() and p.is_symlink():
            raise WorkdeckSecurityError('Writing through symlinks is blocked.')
        if p.exists() and p.is_dir():
            raise RuntimeError('Cannot write text into a directory.')
        if p.exists() and p.is_file():
            if p.stat().st_size > ctx.max_edit_bytes:
                raise WorkdeckSecurityError('Source exceeds the editor size limit.')
            saved = _make_backup(p, ctx)
            original = saved.read_bytes()
            if b'\r\n' in original and b'\n' not in original.replace(b'\r\n', b''):
                content = content.replace('\r\n', '\n').replace('\n', '\r\n')
            content_bytes = len(content.encode('utf-8'))
            if content_bytes > ctx.max_edit_bytes:
                raise RuntimeError('Content exceeds edit size limit.')
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_name(f'.wd-save-{uuid.uuid4().hex}.tmp')
        fd = os.open(str(tmp), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        try:
            with os.fdopen(fd, 'w', encoding='utf-8', newline='') as fh:
                fh.write(content)
                fh.flush()
                os.fsync(fh.fileno())
            if _revision_conflict(p, expected_revision, expected_mtime):
                raise RuntimeError('File changed while saving. Your draft was kept.')
            if p.exists():
                tmp.chmod(p.stat().st_mode & 0o777)
            os.replace(tmp, p)
            try:
                dir_fd = os.open(str(p.parent), os.O_DIRECTORY)
                try:
                    os.fsync(dir_fd)
                finally:
                    os.close(dir_fd)
            except Exception:
                pass
        finally:
            if tmp.exists():
                try:
                    tmp.unlink()
                except Exception:
                    pass
        audit(ctx.safe_root, 'write', p, bytes=content_bytes)
        st = p.stat()
        return {'ok': True, 'path': str(p), 'mtime': st.st_mtime, 'revision': _file_revision(p), 'stamp': f'{st.st_ino}:{st.st_size}:{st.st_mtime_ns}'}


def mkdir(path: str | Path, ctx: SecurityContext) -> dict:
    p = ensure_action_allowed(path, 'mkdir', ctx)
    p.mkdir(parents=False, exist_ok=False)
    audit(ctx.safe_root, 'mkdir', p)
    return {'ok': True, 'path': str(p)}


def touch(path: str | Path, ctx: SecurityContext, content: str = '') -> dict:
    p = ensure_action_allowed(path, 'touch', ctx)
    validate_filename(p.name)
    if len(content.encode('utf-8')) > ctx.max_edit_bytes:
        raise RuntimeError('Initial file content exceeds edit size limit.')
    with file_lock(ctx, p):
        if p.exists():
            raise FileExistsError(str(p))
        fd = os.open(str(p), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, 'w', encoding='utf-8', newline='') as fh:
            fh.write(content)
            fh.flush()
            os.fsync(fh.fileno())
        audit(ctx.safe_root, 'touch', p, bytes=len(content.encode('utf-8')))
        st = p.stat()
        return {'ok': True, 'path': str(p), 'mtime': st.st_mtime, 'revision': _file_revision(p), 'stamp': f'{st.st_ino}:{st.st_size}:{st.st_mtime_ns}'}


def rename(path: str | Path, new_name: str, ctx: SecurityContext) -> dict:
    p = ensure_action_allowed(path, 'rename', ctx)
    clean = validate_filename(new_name)
    dest = ensure_action_allowed(p.parent / clean, 'rename', ctx)
    if p == dest:
        return {'ok': True, 'path': str(p)}
    first, second = sorted((p, dest))
    with file_lock(ctx, first), file_lock(ctx, second):
        if dest.exists():
            raise FileExistsError(str(dest))
        move_new(p, dest)
        audit(ctx.safe_root, 'rename', dest, old=_rel_to_root(p, ctx))
        return {'ok': True, 'path': str(dest)}


def _trash_path(p: Path, ctx: SecurityContext) -> Path:
    trash = recovery_directory(ctx.safe_root, 'trash')
    stamp = time.strftime('%Y%m%d-%H%M%S')
    # A legal 255-byte source name may leave no room for a timestamp.
    if len(os.fsencode(p.name)) > 222:
        return trash / f"{stamp}-{uuid.uuid4().hex}"
    dest = trash / f'{stamp}-{p.name}'
    i = 2
    while dest.exists() or dest.is_symlink():
        dest = trash / f'{stamp}-{i}-{p.name}'
        i += 1
    return dest


def delete(path: str | Path, ctx: SecurityContext) -> dict:
    p = ensure_action_allowed(path, 'delete', ctx)
    with file_lock(ctx, _trash_index_path(ctx)), file_lock(ctx, p):
        if p.resolve() == ctx.safe_root.resolve():
            raise RuntimeError('Workdeck will not trash its root folder.')
        dest = _trash_path(p, ctx)
        move_new(p, dest)
        try:
            trash_id = _record_trash_entry(p, dest, ctx)
        except Exception:
            if not p.exists():
                move_new(dest, p)
            raise
        audit(ctx.safe_root, 'trash', dest, old=_rel_to_root(p, ctx), trash_id=trash_id)
        return {'ok': True, 'trashed_to': str(dest), 'trash_id': trash_id}


def _duplicate_name(path: Path, number: int | None = None) -> str:
    """Return a shell-friendly duplicate name while preserving compound suffixes."""
    suffixes = '' if path.exists() and path.is_dir() else ''.join(path.suffixes)
    base = path.name[:-len(suffixes)] if suffixes else path.name
    marker = '_copy' if number is None else f'_copy_{number}'
    return f'{base}{marker}{suffixes}'


def duplicate(path: str | Path, ctx: SecurityContext) -> dict:
    p = ensure_action_allowed(path, 'duplicate', ctx)
    dest = p.with_name(_duplicate_name(p))
    i = 2
    while dest.exists() or dest.is_symlink():
        dest = p.with_name(_duplicate_name(p, i))
        i += 1
    dest = ensure_action_allowed(dest, 'duplicate', ctx)
    with file_lock(ctx, dest):
        if p.is_symlink():
            raise WorkdeckSecurityError('Duplicating symlinks is blocked.')
        copy_new(ctx, p, dest)
        audit(ctx.safe_root, 'duplicate', dest, source=_rel_to_root(p, ctx))
        return {'ok': True, 'path': str(dest)}


def properties(path: str | Path, ctx: SecurityContext) -> dict:
    p = authorize(path, 'read', ctx)
    st = p.lstat()
    try:
        import pwd
        owner = pwd.getpwuid(st.st_uid).pw_name
    except Exception:
        owner = str(st.st_uid)
    try:
        import grp
        group = grp.getgrgid(st.st_gid).gr_name
    except Exception:
        group = str(st.st_gid)
    line_count = None
    if p.is_file() and p.stat().st_size <= 500_000 and p.suffix.lower() not in {'.png','.jpg','.jpeg','.gif','.webp','.pdf','.zip','.gz','.bz2','.xz','.npy','.pt','.pth','.h5','.hdf5','.nc','.parquet'}:
        try:
            with p.open('r', encoding='utf-8', errors='replace') as fh:
                line_count = sum(1 for _ in fh)
        except Exception:
            line_count = None
    return {
        'ok': True,
        'name': p.name,
        'path': str(p),
        'parent': str(p.parent),
        'type': 'directory' if p.is_dir() else 'file',
        'extension': p.suffix.lower(),
        'size': st.st_size,
        'modified': st.st_mtime,
        'created': st.st_ctime,
        'permissions': statmod.filemode(st.st_mode),
        'owner': owner,
        'group': group,
        'mime': mimetypes.guess_type(str(p))[0] or '',
        'line_count': line_count,
        'is_symlink': p.is_symlink(),
        'resolved': str(p.resolve()),
    }
