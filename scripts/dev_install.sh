#!/usr/bin/env bash
set -euo pipefail
python -m pip install -e '.[dev]'
jupyter-workdeck-config enable
