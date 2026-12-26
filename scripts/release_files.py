"""Enumerate and validate public source files without modifying a checkout."""

from __future__ import annotations

import hashlib
import json
import os
import re
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TOP = {
    "README.md",
    "LICENSE",
    "RELEASE.md",
    "CONTRIBUTING.md",
    "MANIFEST.in",
    "pyproject.toml",
    "package.json",
    "package-lock.json",
    "eslint.config.js",
    ".gitignore",
    ".gitattributes",
}
FOLDERS = {"src", "tests", "docs", "scripts", "examples", "frontend_tests", ".github"}
SKIP = {
    "__pycache__",
    "node_modules",
    ".pytest_cache",
    ".nox",
    ".tox",
    ".ruff_cache",
    ".mypy_cache",
    ".venv",
    "build",
    "dist",
    ".ipynb_checkpoints",
    ".git",
    ".pyright",
}
EXTENSIONS = {
    ".py",
    ".js",
    ".css",
    ".md",
    ".txt",
    ".json",
    ".yml",
    ".sh",
    ".ipynb",
    ".csv",
    ".geojson",
    ".vasp",
    ".xyz",
    ".sbatch",
}
# Only individually reviewed screenshots may enter a public archive.
REVIEWED_MEDIA = {
    "docs/media/compare.png": "635ec1c5aac0d6e57ddd8c2b3c8a575aa642595499db6b5ef23265a07c76b3af",
    "docs/media/map.png": "9e1b0657bd6c314bbc32ba150f15951a93155e413100f87067b2a30e167bc2e0",
    "docs/media/notebook.png": "aa6786f812ac78aa94bdfee33844c534709512258d939faa0a1264dd78d62f1f",
    "docs/media/structure.png": "0a01b14593c852c7da8424875085850e9ce13ebee6aff329679b33d6b926e20e",
    "docs/media/survey.png": "9b463e9f67c34855d397e1e70fff20211728fb0a7e54690c3e4f39e631e1438a",
    "docs/media/tour.gif": "90d850b7c31f77a8b98105dd08352f3070fcc729b5f30aa06b0018b4091952b0",
    "docs/media/workspace.png": "0c6ee0971072aeaea04df0f600afd715a75f8f1db9236668f6b737ef34342af4"
}
PATTERNS = {
    "absolute home path": re.compile(
        rb"(?i)(?:/(?:home|Users)/[\w.-]+|[a-z]:[\\/]+Users[\\/]+[\w.-]+)"
    ),
    "private key": re.compile(rb"-----BEGIN (?:[A-Z]+ )?PRIVATE KEY-----"),
    "embedded secret": re.compile(
        rb"(?:gh[pousr]_[A-Za-z0-9]{36,}|AKIA[A-Z0-9]{16}|[?&]token=[A-Za-z0-9_-]{24,})"
    ),
}


def public_files(root: Path):
    for directory, folders, names in os.walk(root, topdown=True):
        base = Path(directory)
        folders[:] = sorted(
            name
            for name in folders
            if name not in SKIP
            and not name.endswith(".egg-info")
            and (base != root or name in FOLDERS)
        )
        for name in folders:
            if (base / name).is_symlink():
                raise ValueError(f"Linked source directory: {name}")
        for name in sorted(names):
            p = base / name
            if (base == root and name not in TOP) or name in {".DS_Store", ".coverage"}:
                continue
            if p.suffix in {".pyc", ".pyo"}:
                continue
            rel = p.relative_to(root).as_posix()
            if p.is_symlink() or not p.is_file():
                raise ValueError(f"Unexpected file type: {rel}")
            if base != root and (
                name.startswith(".")
                or (p.suffix not in EXTENSIONS and rel not in REVIEWED_MEDIA and rel != "examples/MoS2/qe.out")
            ):
                raise ValueError(f"Unexpected release file: {rel}")
            yield rel, p


def check_file(rel: str, data: bytes, deny: list[str]) -> None:
    if rel in REVIEWED_MEDIA:
        if hashlib.sha256(data).hexdigest() != REVIEWED_MEDIA[rel]:
            raise ValueError(f"Review the changed release media before packaging: {rel}")
        return
    raw = rel.encode() + b"\n" + data
    for reason, pattern in PATTERNS.items():
        if pattern.search(raw):
            raise ValueError(f"{reason} in {rel}")
    folded = raw.decode("utf-8").casefold()
    if any(word and word.casefold() in folded for word in deny):
        raise ValueError(f"Private identifier in {rel}")
    if rel.endswith(".ipynb"):
        notebook = json.loads(data)
        if any(
            c.get("outputs") or c.get("execution_count") is not None or c.get("attachments")
            for c in notebook["cells"]
        ) or notebook["metadata"].get("widgets"):
            raise ValueError(f"Clear notebook outputs and attachments in {rel}")


def main():
    deny = os.environ.get("WORKDECK_PRIVATE_TERMS", "").split(",")
    sources = list(public_files(ROOT))
    for rel, p in sources:
        check_file(rel, p.read_bytes(), deny)
    print(f"Checked {len(sources)} release files")
    if len(sys.argv) == 2:
        from release_check import extract_version

        folder = "jupyter_workdeck-" + extract_version()
        output = Path(sys.argv[1]) / (folder + "-source.zip")
        output.parent.mkdir(exist_ok=True, parents=True)
        with zipfile.ZipFile(output, "x", compression=zipfile.ZIP_DEFLATED) as archive:
            for rel, p in sources:
                archive.write(p, folder + "/" + rel)
        print(f"Created {output}")
    elif len(sys.argv) != 1:
        raise SystemExit("usage: python scripts/release_files.py [output-directory]")


if __name__ == "__main__":
    main()
