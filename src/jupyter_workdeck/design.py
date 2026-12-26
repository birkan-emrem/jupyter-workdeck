from __future__ import annotations

import json
from functools import lru_cache
from importlib.resources import files
from typing import Any


@lru_cache(maxsize=1)
def design_manifest() -> dict[str, Any]:
    raw = (files("jupyter_workdeck.frontend") / "design_manifest.json").read_text(encoding="utf-8")
    data = json.loads(raw)
    if data.get("schema_version") != 1:
        raise RuntimeError("Unsupported Jupyter Workdeck design manifest")
    return data


def design_manifest_json() -> str:
    return json.dumps(design_manifest(), ensure_ascii=False, separators=(",", ":"))


def _ids(key: str) -> tuple[str, ...]:
    return tuple(str(item["id"]) for item in design_manifest()[key])


STYLE_IDS = _ids("styles")
APPEARANCE_IDS = _ids("appearances")
DENSITY_IDS = _ids("densities")


def validate_style(value: str = "auto") -> str:
    value = str(value or "auto").strip().lower()
    allowed = ("auto", *STYLE_IDS)
    if value not in allowed:
        raise ValueError("style must be one of: " + ", ".join(allowed))
    return value


def validate_appearance(value: str = "auto") -> str:
    value = str(value or "auto").strip().lower()
    allowed = ("auto", *APPEARANCE_IDS)
    if value not in allowed:
        raise ValueError("appearance must be one of: " + ", ".join(allowed))
    return value


def validate_density(value: str = "auto") -> str:
    value = str(value or "auto").strip().lower()
    allowed = ("auto", *DENSITY_IDS)
    if value not in allowed:
        raise ValueError("density must be one of: " + ", ".join(allowed))
    return value


def validate_design(style: str = "auto", appearance: str = "auto", density: str = "auto") -> tuple[str, str, str]:
    return validate_style(style), validate_appearance(appearance), validate_density(density)
