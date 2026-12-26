#!/usr/bin/env python3
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VERSION_FILE = ROOT / "src" / "jupyter_workdeck" / "constants.py"
PYPROJECT = ROOT / "pyproject.toml"
README = ROOT / "README.md"
SECURITY = ROOT / "docs" / "SECURITY.md"
PACKAGE_JSON = ROOT / "package.json"


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def extract_version() -> str:
    m = re.search(r'^VERSION\s*=\s*["\']([^"\']+)["\']', read(VERSION_FILE), re.M)
    if not m:
        raise SystemExit("Could not find VERSION in src/jupyter_workdeck/constants.py")
    return m.group(1)


def require(condition: bool, message: str) -> None:
    if not condition:
        raise SystemExit(f"ERROR: {message}")


def run(cmd: list[str]) -> None:
    print("+", " ".join(cmd))
    subprocess.run(cmd, cwd=ROOT, check=True, env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"})


def main() -> int:
    version = extract_version()
    print(f"Checking Workdeck {version}")

    pyproject = read(PYPROJECT)
    readme = read(README)
    security = read(SECURITY)
    package_json = read(PACKAGE_JSON)

    require(
        'dynamic = ["version"]' in pyproject
        and 'version = {attr = "jupyter_workdeck.constants.VERSION"}' in pyproject,
        "Build metadata must use the package version",
    )
    npm_version = re.sub(r"rc(\d+)$", r"-rc.\1", version)
    require(
        f'"version": "{npm_version}"' in package_json,
        "package.json version does not match constants.py",
    )
    require(f"Workdeck v{version}" in readme, "README does not mention current version")
    require(f"Workdeck v{version}" in security, "SECURITY.md does not mention current version")
    require(
        version in (ROOT / "RELEASE.md").read_text(encoding="utf-8"), "RELEASE.md version mismatch"
    )
    require(
        "actions=False" in readme and "editor=False" in readme,
        "README should document read-only defaults",
    )
    require(
        "Review changes" in readme, "README should document the optional Review changes workflow"
    )
    require("watch=True" in readme, "README should document watch mode")
    require("workspace()" in readme, "README should document the workspace entry point")

    run([sys.executable, "scripts/release_files.py"])
    run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider"])

    if shutil.which("node"):
        frontend_tests = sorted(
            str(path.relative_to(ROOT)) for path in (ROOT / "frontend_tests").glob("*.test.js")
        )
        run(["node", "--test", *frontend_tests])

    print("Release check complete.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
