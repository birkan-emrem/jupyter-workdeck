from __future__ import annotations

from collections.abc import Mapping
from typing import Any


class RequestValidationError(ValueError):
    """Raised when a Workdeck HTTP request contains invalid input."""


def require_mapping(value: Any) -> dict[str, Any]:
    if value is None:
        return {}
    if not isinstance(value, Mapping):
        raise RequestValidationError("Request body must be a JSON object.")
    return dict(value)


def bounded_text(
    body: Mapping[str, Any],
    name: str,
    *,
    default: str = "",
    max_length: int,
    allow_empty: bool = True,
) -> str:
    value = body.get(name, default)
    if value is None:
        value = default
    if not isinstance(value, str):
        raise RequestValidationError(f"{name} must be a string.")
    if not allow_empty and not value:
        raise RequestValidationError(f"{name} is required.")
    if len(value) > max_length:
        raise RequestValidationError(f"{name} exceeds the {max_length}-character limit.")
    return value


def bounded_int(
    body: Mapping[str, Any],
    name: str,
    *,
    default: int,
    minimum: int,
    maximum: int,
) -> int:
    value = body.get(name, default)
    if value in (None, ""):
        value = default
    if isinstance(value, bool):
        raise RequestValidationError(f"{name} must be an integer.")
    try:
        parsed = int(value)
    except (TypeError, ValueError) as exc:
        raise RequestValidationError(f"{name} must be an integer.") from exc
    if parsed < minimum or parsed > maximum:
        raise RequestValidationError(f"{name} must be between {minimum} and {maximum}.")
    return parsed
