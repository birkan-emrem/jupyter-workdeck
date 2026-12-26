from __future__ import annotations

import contextlib
import hashlib
import os
import time
from collections.abc import Iterator
from pathlib import Path

from .security import SecurityContext, WorkdeckSecurityError, private_append_fd, recovery_directory

try:  # Unix; Windows falls back to atomic lockfile creation.
    import fcntl  # type: ignore
except Exception:  # pragma: no cover - platform dependent
    fcntl = None  # type: ignore


def _lock_dir(ctx: SecurityContext) -> Path:
    return recovery_directory(ctx.safe_root, "locks")


def _lock_name(path: Path) -> str:
    digest = hashlib.sha256(str(path).encode("utf-8", errors="replace")).hexdigest()[:32]
    return f"{digest}.lock"


@contextlib.contextmanager
def file_lock(ctx: SecurityContext, path: Path, *, timeout: float = 10.0) -> Iterator[None]:
    """Best-effort per-file lock for destructive operations.

    This is not a cross-machine security boundary. It prevents two Workdeck GUI
    outputs in the same local environment from racing on the same file/index.
    """
    lock_path = _lock_dir(ctx) / _lock_name(path.resolve(strict=False))
    start = time.monotonic()
    if fcntl is not None:
        with os.fdopen(private_append_fd(lock_path), "a", encoding="utf-8") as fh:
            while True:
                try:
                    fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                    break
                except BlockingIOError:
                    if time.monotonic() - start > timeout:
                        raise WorkdeckSecurityError("File is busy in another Workdeck operation. Try again.")
                    time.sleep(0.05)
            try:
                fh.seek(0)
                fh.truncate()
                fh.write(f"pid={os.getpid()} time={time.time()} path={path}\n")
                fh.flush()
                yield
            finally:
                try:
                    fcntl.flock(fh.fileno(), fcntl.LOCK_UN)
                except Exception:
                    pass
    else:  # pragma: no cover - mainly Windows fallback
        token = f"pid={os.getpid()} time={time.time()} path={path}\n"
        fd: int | None = None
        while True:
            try:
                fd = os.open(str(lock_path), os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
                os.write(fd, token.encode("utf-8", errors="replace"))
                break
            except FileExistsError:
                # Remove stale locks older than 60 seconds.
                try:
                    if time.time() - lock_path.stat().st_mtime > 60:
                        lock_path.unlink()
                        continue
                except Exception:
                    pass
                if time.monotonic() - start > timeout:
                    raise WorkdeckSecurityError("File is busy in another Workdeck operation. Try again.")
                time.sleep(0.05)
        try:
            yield
        finally:
            if fd is not None:
                try:
                    os.close(fd)
                except Exception:
                    pass
            try:
                lock_path.unlink()
            except Exception:
                pass
