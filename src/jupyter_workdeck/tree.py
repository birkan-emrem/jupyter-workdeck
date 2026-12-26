from __future__ import annotations

import hashlib
import mimetypes
import os
import stat
from pathlib import Path

from .filetypes import describe_path
from .security import SecurityContext, authorize, is_sensitive_path, is_workdeck_internal


def _inside_root(path: Path, root: Path) -> bool:
    try:
        path.relative_to(root)
        return True
    except ValueError:
        return False


def list_dir(
    path: str | Path,
    ctx: SecurityContext,
    max_items: int | None = None,
    *,
    show_hidden: bool = False,
    offset: int = 0,
) -> dict:
    max_items = ctx.max_tree_items if max_items is None else min(max_items, ctx.max_tree_items)
    root = authorize(path, "list", ctx)
    if not root.exists():
        return {"error": "Path does not exist", "path": str(root), "items": []}
    if not root.is_dir():
        return {"error": "Path is not a directory", "path": str(root), "items": []}
    items = []
    try:
        offset = max(0, int(offset))
        hidden = 0
        children = []
        # Use d_type for sorting where available. Only stat the current page.
        with os.scandir(root) as entries:
            for entry in entries:
                if entry.name == ".jupyter-workdeck" or entry.name.startswith(
                    (".workdeck-copy-", ".workdeck-upload-")
                ):
                    continue
                if entry.name.startswith(".") and not show_hidden:
                    hidden += 1
                    continue
                try:
                    if (
                        entry.is_symlink()
                        and ctx.hide_workdeck_internals
                        and is_workdeck_internal(
                            Path(entry.path).resolve(strict=False), ctx.safe_root
                        )
                    ):
                        continue
                    children.append(
                        (not entry.is_dir(follow_symlinks=False), entry.name.casefold(), entry.name)
                    )
                except (OSError, RuntimeError):
                    continue
        children.sort()
        max_items = max(1, max_items)
        if offset and offset >= len(children):
            offset = max(0, (len(children) - 1) // max_items * max_items)
        truncated = len(children) > offset + max_items
        for _, _, name in children[offset : offset + max_items]:
            child = root / name
            try:
                st = child.lstat()
                is_link = stat.S_ISLNK(st.st_mode)
                # Do not follow symlinks for display classification unless they are normal inside-root dirs.
                is_dir = stat.S_ISDIR(st.st_mode)
                meta = describe_path(child, is_dir)
                resolved = child.resolve(strict=False) if is_link else child
                try:
                    rel = str(child.relative_to(ctx.safe_root))
                except Exception:
                    rel = child.name
                blocked = is_sensitive_path(child) and not ctx.allow_sensitive
                items.append(
                    {
                        "name": child.name,
                        "path": str(child),
                        "rel": rel,
                        "type": "symlink" if is_link else ("directory" if is_dir else "file"),
                        "icon": "link" if is_link else meta["icon"],
                        "emoji": "🔗" if is_link else meta["emoji"],
                        "kind": "symlink" if is_link else meta["kind"],
                        "lang": "" if is_link else meta["lang"],
                        "size": st.st_size,
                        "mtime": st.st_mtime,
                        "stamp": f"{st.st_ino}:{st.st_size}:{st.st_mtime_ns}",
                        "mime": mimetypes.guess_type(child.name)[0] or "",
                        "editable": (not blocked)
                        and (not is_link)
                        and stat.S_ISREG(st.st_mode)
                        and child.suffix.lower()
                        in {
                            ".py",
                            ".md",
                            ".txt",
                            ".json",
                            ".yaml",
                            ".yml",
                            ".toml",
                            ".sh",
                            ".slurm",
                            ".sbatch",
                            ".csv",
                            ".log",
                            ".out",
                            ".err",
                            ".ini",
                            ".cfg",
                            ".conf",
                            ".html",
                            ".css",
                            ".js",
                            ".ts",
                        },
                        "blocked": blocked,
                        "is_symlink": is_link,
                        "resolved_inside_root": _inside_root(resolved, ctx.safe_root),
                    }
                )
            except Exception as e:
                items.append(
                    {"name": child.name, "path": str(child), "type": "error", "error": str(e)}
                )
        stamp = hashlib.blake2b(digest_size=16)
        stamp.update(
            repr((str(root), offset, show_hidden, len(children), hidden, max_items)).encode(
                "utf-8", "surrogatepass"
            )
        )
        for item in items:
            stamp.update(
                repr(
                    (
                        item["name"],
                        item.get("stamp"),
                        item["type"],
                        item.get("blocked"),
                        item.get("resolved_inside_root"),
                        item.get("error"),
                    )
                ).encode("utf-8", "surrogatepass")
            )
        return {
            "path": str(root),
            "parent": str(root.parent),
            "items": items,
            "fingerprint": stamp.hexdigest(),
            "truncated": truncated,
            "total": len(children),
            "offset": offset,
            "hidden": hidden,
            "limit": max_items,
        }
    except PermissionError:
        return {"error": "Permission denied", "path": str(root), "items": []}
