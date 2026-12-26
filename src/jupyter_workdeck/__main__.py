from __future__ import annotations

import sys

from .apps_cli import main as apps_main
from .browser_runtime import main as browser_main
from .config_cli import main as config_main


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0] == "config":
        return int(config_main(argv[1:]) or 0)
    if argv and argv[0] == "browser":
        return int(browser_main(argv[1:]) or 0)
    if argv and argv[0] == "apps":
        return int(apps_main(argv[1:]) or 0)
    print(
        "usage: python -m jupyter_workdeck "
        "config [enable|disable|status|check] [--user] | config diagnose [--check-imports] | "
        "browser [check|doctor|install|open|start|status|stop] | "
        "apps [catalog|list|add|remove|enable|disable|validate|test|doctor|sessions|stop]"
    )
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
