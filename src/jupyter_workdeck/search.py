from __future__ import annotations

from pathlib import Path

from .constants import EDITABLE_EXTENSIONS
from .filetypes import describe_path
from .security import SecurityContext, authorize, is_sensitive_path, is_workdeck_internal

SKIP_DIR_NAMES = {
    ".jupyter-workdeck",
    ".git",
    "__pycache__",
    ".pytest_cache",
    ".ipynb_checkpoints",
    ".mypy_cache",
    ".ruff_cache",
    ".tox",
    ".venv",
    "venv",
    "node_modules",
    "build",
    "dist",
}

MAX_CONTENT_FILE_BYTES = 200_000
MAX_MATCHES_PER_FILE = 3


def _inside(path: Path, root: Path) -> bool:
    try:
        path.resolve(strict=False).relative_to(root.resolve(strict=True))
        return True
    except Exception:
        return False


def _content_searchable(path: Path, ctx: SecurityContext) -> tuple[bool, str]:
    if path.is_symlink():
        return False, "symlink"
    if not path.is_file():
        return False, "not-file"
    if is_sensitive_path(path) and not ctx.allow_sensitive:
        return False, "sensitive"
    if path.suffix.lower() not in EDITABLE_EXTENSIONS:
        return False, "unsupported"
    try:
        if path.stat().st_size > MAX_CONTENT_FILE_BYTES:
            return False, "too-large"
    except OSError:
        return False, "stat-failed"
    return True, "ok"


def _find_content_matches(path: Path, query: str) -> list[dict]:
    q = query.lower()
    matches: list[dict] = []
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except Exception:
        return matches
    for lineno, line in enumerate(text.splitlines(), 1):
        idx = line.lower().find(q)
        if idx < 0:
            continue
        start = max(0, idx - 45)
        end = min(len(line), idx + len(query) + 75)
        snippet = line[start:end].strip()
        matches.append({"line": lineno, "snippet": snippet})
        if len(matches) >= MAX_MATCHES_PER_FILE:
            break
    return matches


def search_workspace(
    path: str | Path,
    query: str,
    ctx: SecurityContext,
    *,
    max_results: int = 80,
    max_scanned: int | None = None,
    include_content: bool = False,
    show_hidden: bool = False,
) -> dict:
    """Search under a Workdeck root.

    By default this searches file and folder names only. When ``include_content``
    is true, it also scans small text-like files that Workdeck would normally
    allow for editing/previewing. Content search stays root-scoped, skips
    Workdeck internals/caches, does not follow symlinks, and avoids sensitive
    files unless the desktop session was explicitly created with
    ``allow_sensitive=True``.
    """
    root = authorize(path, "list", ctx)
    if not root.exists() or not root.is_dir():
        return {"ok": False, "error": "Search path is not a directory.", "results": []}

    q_raw = str(query or "").strip()
    q = q_raw.lower()
    if len(q) < 1:
        return {"ok": True, "query": query, "root": str(root), "results": [], "scanned": 0, "truncated": False, "include_content": bool(include_content)}

    max_results = max(1, min(int(max_results or 80), 200))
    max_scanned = max_scanned or max(500, min(ctx.max_tree_items * 5, 10000))
    safe_root = ctx.safe_root.resolve(strict=True)
    results: list[dict] = []
    scanned = 0
    files_content_scanned = 0
    skipped_sensitive = 0
    skipped_large = 0
    truncated = False

    stack = [root]
    while stack and len(results) < max_results:
        cur = stack.pop()
        try:
            entries = sorted(cur.iterdir(), key=lambda p: (not p.is_dir() if not p.is_symlink() else True, p.name.lower()))
        except (PermissionError, OSError):
            continue
        for child in entries:
            scanned += 1
            if scanned > max_scanned:
                truncated = True
                stack.clear()
                break
            try:
                is_link = child.is_symlink()
                resolved = child.resolve(strict=False)
                if is_link and not _inside(child, safe_root):
                    continue
                if not _inside(child, safe_root):
                    continue
                if is_workdeck_internal(resolved, safe_root):
                    continue
                name_lower = child.name.lower()
                blocked = is_sensitive_path(child) and not ctx.allow_sensitive
                if not show_hidden and child.name.startswith("."):
                    if blocked:
                        skipped_sensitive += 1
                    continue
                is_dir = False if is_link else child.is_dir()
                if is_dir and child.name in SKIP_DIR_NAMES:
                    continue

                try:
                    rel = str(child.relative_to(safe_root))
                except Exception:
                    rel = child.name

                name_match = q in name_lower
                content_matches: list[dict] = []
                content_match = False
                skip_reason = ""
                if include_content and not is_dir and not is_link:
                    ok_content, skip_reason = _content_searchable(child, ctx)
                    if ok_content:
                        files_content_scanned += 1
                        content_matches = _find_content_matches(child, q_raw)
                        content_match = bool(content_matches)
                    elif skip_reason == "sensitive":
                        skipped_sensitive += 1
                    elif skip_reason == "too-large":
                        skipped_large += 1

                if name_match or content_match:
                    meta = describe_path(child, is_dir)
                    st = child.lstat()
                    results.append({
                        "name": child.name,
                        "path": str(child),
                        "rel": rel,
                        "type": "symlink" if is_link else ("directory" if is_dir else "file"),
                        "emoji": "🔗" if is_link else meta["emoji"],
                        "kind": "symlink" if is_link else meta["kind"],
                        "size": st.st_size,
                        "mtime": st.st_mtime,
                        "blocked": blocked,
                        "match": "name" if name_match else "content",
                        "content_matches": content_matches,
                    })
                    if len(results) >= max_results:
                        truncated = True
                        break
                if is_dir:
                    stack.append(child)
            except OSError:
                continue
    return {
        "ok": True,
        "query": query,
        "root": str(root),
        "results": results,
        "scanned": scanned,
        "truncated": truncated,
        "max_results": max_results,
        "include_content": bool(include_content),
        "files_content_scanned": files_content_scanned,
        "skipped_sensitive": skipped_sensitive,
        "skipped_large": skipped_large,
        "max_content_file_bytes": MAX_CONTENT_FILE_BYTES,
    }
