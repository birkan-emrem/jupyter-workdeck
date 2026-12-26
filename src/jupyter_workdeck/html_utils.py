from __future__ import annotations

import json
from typing import Any


def json_script(value: Any) -> str:
    """Serialize JSON safely for a ``script[type=application/json]`` element.

    Script elements are raw-text elements, so HTML entity escaping would corrupt
    values read through ``textContent``. Unicode escapes preserve the exact JSON
    value while preventing ``</script>`` termination and related parser hazards.
    """
    payload = json.dumps(value, ensure_ascii=False)
    return (
        payload.replace("&", "\\u0026")
        .replace("<", "\\u003c")
        .replace(">", "\\u003e")
        .replace("\u2028", "\\u2028")
        .replace("\u2029", "\\u2029")
    )


__all__ = ["json_script"]
