#!/usr/bin/env python3
from __future__ import annotations

import argparse
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

REQUIRED_FILES = [
    "README.md",
    "RELEASE.md",
    "CONTRIBUTING.md",
    "docs/INSTALLATION.md",
    "docs/QUICKSTART.md",
    "docs/STYLES.md",
    "docs/SECURITY.md",
    "docs/THREAT_MODEL.md",
    "docs/TESTING.md",
    "docs/TROUBLESHOOTING.md",
    "docs/MANUAL_TEST_20_STEPS.md",
    "docs/API.md",
    ".github/workflows/ci.yml",
    ".github/workflows/security.yml",
    "scripts/release_check.py",
    "package-lock.json",
    "MANIFEST.in",
]


def read(path: str) -> str:
    return (ROOT / path).read_text(encoding="utf-8")


def require(ok: bool, message: str) -> None:
    if not ok:
        raise SystemExit(f"ERROR: {message}")


def run(cmd: list[str], *, required: bool = True) -> None:
    print("+", " ".join(cmd))
    try:
        subprocess.run(cmd, cwd=ROOT, check=True)
    except (subprocess.CalledProcessError, FileNotFoundError) as exc:
        if required:
            raise SystemExit(f"ERROR: command failed: {' '.join(cmd)}") from exc
        print(f"SKIP/FAIL optional command: {' '.join(cmd)}")


def extract_version() -> str:
    m = re.search(
        r'^VERSION\s*=\s*["\']([^"\']+)["\']', read("src/jupyter_workdeck/constants.py"), re.M
    )
    require(bool(m), "VERSION missing from src/jupyter_workdeck/constants.py")
    return m.group(1)


def check_metadata(version: str) -> None:
    pyproject = read("pyproject.toml")
    readme = read("README.md")
    security = read("docs/SECURITY.md")
    package_json = read("package.json")
    require(
        'dynamic = ["version"]' in pyproject
        and 'version = {attr = "jupyter_workdeck.constants.VERSION"}' in pyproject,
        "Build metadata must use the package version",
    )
    npm_version = re.sub(r"rc(\d+)$", r"-rc.\1", version)
    require(f'"version": "{npm_version}"' in package_json, "package.json version mismatch")
    require(f"Workdeck v{version}" in readme, "README missing current version")
    require(f"Workdeck v{version}" in security, "SECURITY.md missing current version")
    require(
        version in (ROOT / "RELEASE.md").read_text(encoding="utf-8"), "RELEASE.md version mismatch"
    )
    for term in [
        "watch=True",
        "workspace()",
        "monitor_cells=True",
        "Review changes",
        "actions=True",
    ]:
        require(term in readme, f"README missing {term}")
    for dep in ["pytest", "ruff", "bandit", "pip-audit", "pyright", "twine", "build"]:
        require(dep in pyproject, f"pyproject dev extra/config missing {dep}")


def check_required_files() -> None:
    for rel in REQUIRED_FILES:
        require((ROOT / rel).exists(), f"required release file missing: {rel}")


def check_workflows() -> None:
    ci = read(".github/workflows/ci.yml")
    sec = read(".github/workflows/security.yml")
    for py in ["3.10", "3.11", "3.12"]:
        require(py in ci, f"CI matrix missing Python {py}")
    for step in ("ubuntu-latest", "WORKDECK_REQUIRE_X11", "verify_launcher.py", "check_vendor.py"):
        require(step in ci, f"Linux release checks missing {step}")
    for workflow in (ci, sec):
        require("contents: read" in workflow, "Limit workflow permissions")
        for action in re.findall(r"uses:\s*(\S+)", workflow):
            require(bool(re.fullmatch(r"[^@]+@[0-9a-f]{40}", action)), f"Unpinned action {action}")
    for tool in ["ruff", "pyright", "bandit", "pip-audit"]:
        require(tool in sec, f"security workflow missing {tool}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Workdeck release/audit validation")
    parser.add_argument("--quick", action="store_true", help="skip optional external audit tools")
    args = parser.parse_args()

    version = extract_version()
    print(f"Auditing Workdeck {version}")
    check_required_files()
    check_metadata(version)
    check_workflows()

    run([sys.executable, "scripts/release_check.py"])

    if args.quick:
        print(
            "SKIP distribution build in --quick mode; release packaging validates the wheel separately"
        )
    else:
        run([sys.executable, "-m", "build"])
        dist_files = sorted(
            str(p.relative_to(ROOT))
            for p in (ROOT / "dist").glob("*")
            if p.name.endswith((".whl", ".tar.gz"))
        )
        if dist_files:
            run([sys.executable, "-m", "twine", "check", "--strict", *dist_files])

    if not args.quick:
        for cmd in (
            ["ruff", "check", "."],
            ["pyright"],
            ["bandit", "-r", "src/jupyter_workdeck", "-c", "pyproject.toml", "-ll"],
            ["pip-audit"],
        ):
            if shutil.which(cmd[0]):
                run(cmd)
            else:
                print(f"SKIP optional tool not installed: {cmd[0]}")

    print("Release audit complete.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
