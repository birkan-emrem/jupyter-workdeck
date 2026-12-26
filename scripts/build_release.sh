#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/.."
out="${1:-dist}"
python scripts/release_check.py
python -m build --outdir "$out"
python -m twine check --strict "$out"/*.whl "$out"/*.tar.gz
python scripts/release_files.py "$out"
