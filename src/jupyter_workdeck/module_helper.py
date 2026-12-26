from __future__ import annotations

import argparse
import contextlib
import os
import subprocess
import sys


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("--backend-kind", required=True)
    parser.add_argument("--backend", required=True)
    parser.add_argument("modules", nargs=argparse.REMAINDER)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    modules = list(args.modules)
    if modules and modules[0] == "--":
        modules = modules[1:]
    command = [args.backend, "python", "load", *modules]
    result = subprocess.run(
        command,
        env=dict(os.environ),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        check=False,
    )
    if result.stderr:
        sys.stderr.write(result.stderr)
    if result.returncode != 0:
        return int(result.returncode or 1)
    namespace = {"os": os, "sys": sys}
    try:
        with contextlib.redirect_stdout(sys.stderr):
            exec(compile(result.stdout, "<module-backend>", "exec"), namespace, namespace)  # nosec B102
    except Exception as error:
        sys.stderr.write(f"Could not apply module environment: {error}\n")
        return 2
    values = [f"{key}={value}".encode("utf-8", errors="surrogateescape") for key, value in os.environ.items()]
    os.write(sys.stdout.fileno(), b"\0".join(values) + b"\0")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
