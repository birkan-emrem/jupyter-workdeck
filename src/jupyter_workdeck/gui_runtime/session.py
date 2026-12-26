from __future__ import annotations

from collections.abc import Callable, Iterable
from typing import Any

from .process import pid_alive


def required_pids_alive(
    state: dict[str, Any] | None,
    keys: Iterable[str],
    *,
    predicate: Callable[[int | None], bool] = pid_alive,
) -> bool:
    if not state:
        return False
    return all(predicate(state.get(key)) for key in keys)


__all__ = ["required_pids_alive"]
