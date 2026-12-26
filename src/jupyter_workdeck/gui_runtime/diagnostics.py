from __future__ import annotations

import shutil
from collections.abc import Iterable


def executable_any(names: Iterable[str]) -> str | None:
    """Return the first executable available on ``PATH``."""
    for name in names:
        hit = shutil.which(str(name))
        if hit:
            return hit
    return None


__all__ = ["executable_any"]
