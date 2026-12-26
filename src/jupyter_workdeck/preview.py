from __future__ import annotations

import base64
import csv
import json
import mimetypes
from pathlib import Path

from .archives import archive_preview
from .constants import BINARY_EXTENSIONS
from .science import scientific_preview
from .security import (
    SecurityContext,
    authorize,
    detect_secrets,
    looks_binary,
)


def preview_file(
    path: str | Path,
    ctx: SecurityContext,
    max_bytes: int | None = None,
    *,
    allow_large: bool = False,
) -> dict:
    normal_limit = ctx.max_preview_bytes
    requested_limit = normal_limit if max_bytes is None else max(1, int(max_bytes))
    hard_limit = 10_000_000
    max_bytes = min(requested_limit, hard_limit) if allow_large else min(requested_limit, normal_limit)
    p = authorize(path, "preview", ctx)
    if not p.exists():
        return {"kind": "error", "message": "Path does not exist"}
    if p.is_symlink():
        # authorize already guarantees the target stays inside the root. Present it as metadata by default.
        return {"kind": "metadata", "name": p.name, "size": 0, "mime": "", "message": "Symlink preview is limited for safety."}
    if p.is_dir():
        return {"kind": "directory", "path": str(p)}
    if not p.is_file():
        return {"kind":"error", "message":"Select a regular file."}
    scientific = archive_preview(p) or scientific_preview(p)
    if scientific:
        return scientific
    size = p.stat().st_size
    suffix = p.suffix.lower()
    mime = mimetypes.guess_type(p.name)[0] or ""
    if size > max_bytes and not (mime.startswith("image/") or suffix == ".pdf") and not allow_large:
        return {
            "kind": "metadata",
            "name": p.name,
            "size": size,
            "mime": mime,
            "large_text": suffix not in BINARY_EXTENSIONS,
            "preview_limit": normal_limit,
            "override_limit": hard_limit,
            "message": "File is too large for the normal inline preview.",
        }
    if mime.startswith("image/"):
        if size <= min(8_000_000, max(max_bytes, 500_000)):
            data = p.read_bytes()
            return {"kind": "image", "mime": mime, "data": base64.b64encode(data).decode(), "size": size}
        return {"kind": "metadata", "name": p.name, "size": size, "mime": mime, "message": "Image is too large for embedded preview."}
    if suffix == ".pdf":
        # PDFs are already binary and often exceed the text preview limit.
        # Keep a separate, conservative inline PDF cap so ordinary papers
        # (for example 1–10 MB) preview correctly without relaxing text limits.
        pdf_limit = 12_000_000
        if size <= pdf_limit:
            data = p.read_bytes()
            return {"kind": "pdf", "mime": "application/pdf", "data": base64.b64encode(data).decode(), "size": size}
        return {"kind": "metadata", "name": p.name, "size": size, "mime": "application/pdf", "message": "PDF is too large for embedded preview. Use Insert PDF snippet or open it externally."}
    if suffix == ".csv":
        rows = []
        if size > max_bytes and not allow_large:
            return {
                "kind": "metadata",
                "name": p.name,
                "size": size,
                "mime": mime,
                "large_text": True,
                "preview_limit": normal_limit,
                "override_limit": hard_limit,
                "message": "CSV is too large for the normal preview.",
            }
        with p.open("r", encoding="utf-8", errors="replace", newline="") as f:
            reader = csv.reader(f)
            for i, row in enumerate(reader):
                rows.append(row)
                if i >= 100:
                    break
        return {"kind": "csv", "rows": rows, "size": size, "truncated": len(rows) >= 100}
    if suffix == ".json":
        with p.open("rb") as f:
            data = f.read(max_bytes + 1)
        truncated = size > max_bytes or len(data) > max_bytes
        text = data[:max_bytes].decode("utf-8", errors="replace")
        if truncated:
            return {"kind": "text", "text": text, "size": size, "truncated": True}
        try:
            obj = json.loads(text)
            formatted = json.dumps(obj, indent=2)
            return {"kind": "json", "text": formatted[:max_bytes], "size": size, "truncated": len(formatted.encode("utf-8")) > max_bytes}
        except (json.JSONDecodeError, UnicodeDecodeError):
            return {"kind": "text", "text": text, "size": size, "truncated": False}
    with p.open("rb") as f:
        data = f.read(max_bytes)
    if suffix in BINARY_EXTENSIONS or looks_binary(data):
        return {"kind": "metadata", "name": p.name, "size": size, "mime": mime, "message": "Binary or unsupported preview"}
    text = data.decode("utf-8", errors="replace")
    large_warning = None
    if allow_large and size > max_bytes:
        large_warning = f"Showing the first {max_bytes:,} bytes of a {size:,}-byte file (read-only partial preview)."
    elif allow_large and size > normal_limit:
        large_warning = "Large-file read-only preview enabled."
    secrets = detect_secrets(text)
    if secrets:
        redacted = text
        for s in secrets:
            redacted = redacted.replace(s, "[REDACTED]")
        warning = "Possible secrets redacted"
        if large_warning:
            warning += " · " + large_warning
        return {"kind": "text", "text": redacted, "size": size, "truncated": size > max_bytes, "warning": warning}
    result = {"kind": "text", "text": text, "size": size, "truncated": size > max_bytes}
    if large_warning:
        result["warning"] = large_warning
    return result
