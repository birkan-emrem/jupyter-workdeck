"""Root-scoped transfers for the file panel. Every destination is create-only."""

from __future__ import annotations

import base64
import binascii
import ctypes
import io
import os
import stat
import sys
import tempfile
import zipfile
from contextlib import ExitStack
from pathlib import Path

from .audit import audit
from .locks import file_lock
from .security import (
    SecurityContext,
    WorkdeckSecurityError,
    authorize,
    ensure_action_allowed,
    validate_filename,
)

UPLOAD_LIMIT = 16 * 1024**2
DOWNLOAD_LIMIT = 64 * 1024**2
COPY_LIMIT = 512 * 1024**2
ENTRY_LIMIT = 2500
SELECTION_LIMIT = 100


def move_new(src: Path, dest: Path) -> None:
    """Atomic no-replace rename where the OS provides it."""
    if dest.exists() or dest.is_symlink():
        raise FileExistsError(str(dest))
    if sys.platform in {"linux", "darwin"}:
        libc = ctypes.CDLL(None, use_errno=True)
        args = (os.fsencode(src), os.fsencode(dest))
        if sys.platform == "linux" and hasattr(libc, "renameat2"):
            rc = libc.renameat2(-100, args[0], -100, args[1], 1)
        elif sys.platform == "darwin" and hasattr(libc, "renamex_np"):
            rc = libc.renamex_np(args[0], args[1], 4)
        else:
            raise OSError("No exclusive rename support. Use the terminal for this move.")
        if rc:
            code = ctypes.get_errno()
            raise OSError(code, os.strerror(code), str(dest))
    elif os.name == "nt":
        src.rename(dest)
    else:
        raise OSError("No exclusive rename support. Use the terminal for this move.")


def _check_path(ctx: SecurityContext, name: str, *, write=False) -> Path:
    raw = Path(name)
    if not raw.is_absolute():
        raw = ctx.safe_root / raw
    if not raw.is_relative_to(ctx.safe_root):
        raise WorkdeckSecurityError("Choose a path inside the workspace.")
    if ".jupyter-workdeck" in raw.relative_to(ctx.safe_root).parts:
        raise WorkdeckSecurityError("Recovery folders are private.")
    resolved = (
        ensure_action_allowed(raw, "duplicate", ctx) if write else authorize(raw, "read", ctx)
    )
    if raw != resolved:
        raise WorkdeckSecurityError("Transfers require direct paths without symbolic links.")
    return resolved


def _sources(ctx, body):
    names = body.get("sources")
    if not isinstance(names, list) or not 1 <= len(names) <= SELECTION_LIMIT:
        raise ValueError(f"Select between one and {SELECTION_LIMIT} items.")
    paths = [_check_path(ctx, name) for name in names]
    if len(set(p.name for p in paths)) != len(paths):
        raise ValueError("Select distinct names.")
    if any(p == ctx.safe_root or any(parent in paths for parent in p.parents) for p in paths):
        raise WorkdeckSecurityError("Choose disjoint entries below the workspace root.")
    return paths


def _manifest(ctx, paths, limit):
    """Check all descendants before creating a destination, including dotfiles."""
    stack = list(reversed(paths))
    result = []
    total = 0
    while stack:
        raw = stack.pop()
        p = _check_path(ctx, str(raw))
        st = p.lstat()
        if stat.S_ISDIR(st.st_mode):
            for entry in p.iterdir():
                stack.append(entry)
                if len(result) + len(stack) >= ENTRY_LIMIT:
                    raise ValueError(f"Transfer exceeds {ENTRY_LIMIT} entries.")
        elif stat.S_ISREG(st.st_mode):
            total += st.st_size
        else:
            raise WorkdeckSecurityError("Only ordinary files and directories can be transferred.")
        if total > limit:
            raise ValueError(
                f"Transfer exceeds {limit // 1024**2} MiB. Use the terminal for larger transfers."
            )
        result.append((p, st))
    return result


def _read(p, st):
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    with os.fdopen(os.open(p, flags), "rb") as source:
        now = os.fstat(source.fileno())
        if (
            not stat.S_ISREG(now.st_mode)
            or not os.path.samestat(now, st)
            or now.st_size != st.st_size
        ):
            raise ValueError(f"{p.name} changed. Retry the transfer.")
        data = source.read(st.st_size + 1)
        if len(data) != st.st_size or os.fstat(source.fileno()).st_mtime_ns != st.st_mtime_ns:
            raise ValueError(f"{p.name} changed. Retry the transfer.")
    return data


def download(ctx: SecurityContext, body: dict) -> tuple[str, bytes]:
    paths = _sources(ctx, body)
    entries = _manifest(ctx, paths, DOWNLOAD_LIMIT)
    if len(paths) == 1 and stat.S_ISREG(entries[0][1].st_mode):
        return paths[0].name, _read(*entries[0])
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=2) as bundle:
        for p, st in entries:
            root = next(top for top in paths if top == p or top in p.parents)
            arc = p.relative_to(root.parent).as_posix()
            if "\\" in arc:
                raise ValueError("A filename cannot be represented safely in a ZIP file.")
            if stat.S_ISDIR(st.st_mode):
                bundle.writestr(arc + "/", b"")
            else:
                bundle.writestr(arc, _read(p, st))
    return (paths[0].name if len(paths) == 1 else "workdeck-selection") + ".zip", out.getvalue()


def _write_new(path: Path, data: bytes, mode=0o600):
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(fd, "wb") as target:
            target.write(data)
            target.flush()
            os.fsync(target.fileno())
        path.chmod(mode & 0o700)
    except Exception:
        path.unlink(missing_ok=True)
        raise


def _publish_file(path: Path, data: bytes, mode=0o600):
    # Publish a fully written file, preserving any destination created concurrently.
    with tempfile.TemporaryDirectory(dir=path.parent, prefix=".workdeck-upload-") as work:
        staging = Path(work) / "content"
        _write_new(staging, data, mode)
        os.link(staging, path)


def upload(ctx: SecurityContext, body: dict) -> dict:
    parent = _check_path(ctx, body["path"], write=True)
    name = validate_filename(body["name"])
    dest = _check_path(ctx, str(parent / name), write=True)
    payload = body.get("content")
    if not isinstance(payload, str) or len(payload) > 4 * ((UPLOAD_LIMIT + 2) // 3):
        raise ValueError("Upload up to 16 MiB per file.")
    try:
        data = base64.b64decode(payload, validate=True)
    except (binascii.Error, ValueError) as error:
        raise ValueError("Unreadable upload.") from error
    if len(data) > UPLOAD_LIMIT:
        raise ValueError("Upload up to 16 MiB per file.")
    with file_lock(ctx, dest):
        if dest.exists():
            raise FileExistsError(f"{name} already exists. Choose a new name.")
        _publish_file(dest, data)
    audit(ctx.safe_root, "upload", dest, bytes=len(data))
    return {"ok": True, "path": str(dest), "bytes": len(data)}


def _copy_file(src, dst, st):
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    with os.fdopen(os.open(src, flags), "rb") as inp:
        current = os.fstat(inp.fileno())
        if not stat.S_ISREG(current.st_mode) or not os.path.samestat(current, st):
            raise ValueError(f"{src.name} changed. Retry the transfer.")
        with os.fdopen(os.open(dst, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as out:
            remaining = st.st_size
            while remaining:
                chunk = inp.read(min(remaining, 1024**2))
                if not chunk:
                    raise ValueError(f"{src.name} changed. Retry the transfer.")
                out.write(chunk)
                remaining -= len(chunk)
            if inp.read(1) or os.fstat(inp.fileno()).st_mtime_ns != st.st_mtime_ns:
                raise ValueError(f"{src.name} changed. Retry the transfer.")
            out.flush()
            os.fsync(out.fileno())
    dst.chmod(0o600 | (st.st_mode & 0o100))
    os.utime(dst, ns=(st.st_atime_ns, st.st_mtime_ns))


def copy_new(ctx, src, dest, manifest=None):
    if manifest is None:
        manifest = _manifest(ctx, [src], COPY_LIMIT)
    with tempfile.TemporaryDirectory(dir=dest.parent, prefix=".workdeck-copy-") as td:
        staged = Path(td) / "tree"
        for p, st in manifest:
            if p != src and src not in p.parents:
                continue
            dst = staged / p.relative_to(src)
            if stat.S_ISDIR(st.st_mode):
                dst.mkdir(mode=0o700)
            else:
                _copy_file(p, dst, st)
        if staged.is_dir():
            move_new(staged, dest)
        else:
            os.link(staged, dest)


def transfer(ctx: SecurityContext, body: dict) -> dict:
    parent = _check_path(ctx, body["path"], write=True)
    if not parent.is_dir():
        raise ValueError("Choose an existing destination folder.")
    op = body.get("operation")
    if op not in ("copy", "move"):
        raise ValueError("Choose Copy or Cut.")
    paths = _sources(ctx, body)
    targets = [_check_path(ctx, str(parent / validate_filename(p.name)), write=True) for p in paths]
    if any(parent == p or p in parent.parents for p in paths):
        raise ValueError("Cannot paste a folder into itself.")
    if set(paths) & set(targets):
        raise ValueError("Choose another folder or use Duplicate in this folder.")
    done = []
    with ExitStack() as locks:
        for p in sorted(set(paths + targets)):
            locks.enter_context(file_lock(ctx, p))
        for dest in targets:
            if dest.exists() or dest.is_symlink():
                raise FileExistsError(f"{dest.name} already exists. No items transferred.")
        manifest = _manifest(ctx, paths, COPY_LIMIT)
        try:
            for src, dest in zip(paths, targets):
                if op == "move":
                    if src.stat().st_dev != parent.stat().st_dev:
                        raise ValueError("Cut requires a single filesystem. Copy instead.")
                    original = next(st for p, st in manifest if p == src)
                    if not os.path.samestat(original, src.lstat()):
                        raise ValueError(f"{src.name} changed. Retry the transfer.")
                    move_new(src, dest)
                else:
                    copy_new(ctx, src, dest, manifest)
                done.append({"source": str(src), "path": str(dest)})
                audit(ctx.safe_root, op, dest, source=str(src))
        except Exception as error:
            if not done:
                raise
            return {"ok": True, "completed": done, "partial": True, "message": str(error)}
    return {"ok": True, "completed": done, "partial": False}


def changes(ctx: SecurityContext, body: dict) -> dict:
    """Compare open file signatures. Never send file content to the browser."""
    files = body.get("files", [])
    if not isinstance(files, list) or len(files) > 64:
        raise ValueError("Check at most 64 tabs at a time.")
    output = {}
    for name in files:
        if not isinstance(name, str):
            raise ValueError("Invalid tab path.")
        try:
            p = authorize(name, "read", ctx)
            st = p.stat()
        except (OSError, WorkdeckSecurityError, RuntimeError, ValueError):
            output[name] = None
            continue
        output[name] = (
            f"{st.st_ino}:{st.st_size}:{st.st_mtime_ns}" if stat.S_ISREG(st.st_mode) else None
        )
    return {"ok": True, "stamps": output}
