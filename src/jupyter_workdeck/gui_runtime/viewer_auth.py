from __future__ import annotations

import os
import re
from collections.abc import Mapping
from typing import Any
from urllib.parse import urlparse


def user_key(user: Any) -> str:
    """Return a stable, non-secret identity label from a Jupyter user object."""
    if user is None:
        return ""
    for name in ("username", "name", "display_name"):
        value = getattr(user, name, None)
        if value:
            return str(value)
    if isinstance(user, Mapping):
        for name in ("username", "name", "display_name"):
            value = user.get(name)
            if value:
                return str(value)
    return str(user)


def owner_matches(expected: str, supplied: str) -> bool:
    expected = str(expected or "")
    supplied = str(supplied or "")
    return not expected or bool(supplied and expected == supplied)


def _host_values(headers: Mapping[str, str]) -> set[str]:
    values: set[str] = set()
    for name in ("Host", "X-Forwarded-Host"):
        raw = str(headers.get(name) or "")
        for item in raw.split(","):
            value = item.strip().lower()
            if value:
                values.add(value)
    forwarded = str(headers.get("Forwarded") or "")
    for match in re.finditer(r"(?:^|[;,])\s*host=(?:\"([^\"]+)\"|([^;,\s]+))", forwarded, flags=re.I):
        value = (match.group(1) or match.group(2) or "").strip().lower()
        if value:
            values.add(value)
    return values


def origin_allowed(origin: str, headers: Mapping[str, str], settings: Mapping[str, Any]) -> bool:
    """Validate a viewer Origin while respecting Jupyter/OOD proxy headers."""
    value = str(origin or "")
    if not value or any(c.isspace() or ord(c) < 32 for c in value):
        return False
    try:
        parsed = urlparse(value)
        if (parsed.scheme not in {"http", "https"} or not parsed.hostname
                or parsed.username is not None or parsed.password is not None
                or parsed.path not in ("", "/") or parsed.params or parsed.query or parsed.fragment
                or parsed.port == 0 or parsed.netloc.endswith(":")):
            return False
    except ValueError:
        return False
    normalized = f"{parsed.scheme.lower()}://{parsed.netloc.lower()}".rstrip("/")
    origin_host = parsed.netloc.lower()
    if origin_host in _host_values(headers):
        return True

    trusted: list[str] = []
    env = str(os.environ.get("JUPYTER_WORKDECK_TRUSTED_ORIGINS") or "")
    trusted.extend(item.strip() for item in env.split(",") if item.strip())
    configured = settings.get("jupyter_workdeck_trusted_origins", ())
    if isinstance(configured, str):
        configured = [item.strip() for item in configured.split(",")]
    trusted.extend(str(item).strip() for item in configured if str(item).strip())
    if normalized in {item.rstrip("/").lower() for item in trusted}:
        return True

    allow_origin = str(settings.get("allow_origin") or "").strip()
    if allow_origin == "*":
        return True
    if allow_origin and normalized == allow_origin.rstrip("/").lower():
        return True
    pattern = settings.get("allow_origin_pat")
    if pattern:
        try:
            matcher = pattern.fullmatch if hasattr(pattern, "fullmatch") else re.compile(str(pattern)).fullmatch
            if matcher(normalized):
                return True
        except re.error:
            pass
    return False


__all__ = ["origin_allowed", "owner_matches", "user_key"]
