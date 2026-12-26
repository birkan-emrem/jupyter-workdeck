"""Compare the bundled terminal runtime with the npm lockfile install."""

from __future__ import annotations

import hashlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "src" / "jupyter_workdeck" / "frontend"
TERMINAL = ROOT / "node_modules" / "@xterm"
FILES = {
    "xterm.js": "xterm/lib/xterm.js",
    "xterm.css": "xterm/css/xterm.css",
    "xterm-addon-fit.js": "addon-fit/lib/addon-fit.js",
    "xterm.LICENSE.txt": "xterm/LICENSE",
    "xterm-addon-fit.LICENSE.txt": "addon-fit/LICENSE",
}


def main() -> None:
    for dest, source in FILES.items():
        expected = (TERMINAL / source).read_bytes()
        shipped = (ASSETS / dest).read_bytes()
        if expected != shipped:
            raise SystemExit(f"Bundled asset differs from the locked dependency: {dest}")
        print(hashlib.sha256(shipped).hexdigest(), dest)


if __name__ == "__main__":
    main()
