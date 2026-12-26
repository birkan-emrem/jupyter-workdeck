"""Measure server list calls and IPython output generation on temporary files."""

from __future__ import annotations

import argparse
import json
import os
import statistics
import tempfile
import time
from pathlib import Path


def bench(call, n=7):
    result = call()
    timings = []
    for _ in range(n):
        start = time.perf_counter()
        result = call()
        timings.append((time.perf_counter() - start) * 1000)
    return round(statistics.median(timings), 3), result


def measure(directory, pdb):
    root = directory / "project"
    root.mkdir()
    home = directory / "home"
    home.mkdir()
    os.environ.update(
        HOME=str(home), JUPYTER_WORKDECK_HOME=str(home / "state"), IPYTHONDIR=str(home / "ipython")
    )
    from IPython.core.interactiveshell import InteractiveShell
    from IPython.utils.capture import capture_output
    from traitlets.config import Config

    from jupyter_workdeck import __version__, workspace
    from jupyter_workdeck.science import scientific_preview
    from jupyter_workdeck.security import SecurityContext
    from jupyter_workdeck.tree import list_dir

    config = Config()
    config.HistoryManager.hist_file = ":memory:"
    InteractiveShell.instance(config=config)
    print("Workdeck", __version__)
    if pdb:
        ms, preview = bench(lambda: scientific_preview(pdb))
        print(
            "PDB",
            ms,
            "ms",
            len(preview["frames"][0]),
            "records",
            len(json.dumps(preview).encode()),
            "bytes",
            preview["limited"],
            "limited",
        )
    ctx = SecurityContext(root, allow_actions=True, editor=True)

    def output():
        with capture_output(display=True) as captured:
            workspace("MoS2", ".", actions=True, editor=True)
        return captured.outputs[0].data["text/html"]

    old = Path.cwd()
    try:
        os.chdir(root)
        for count in (8, 2000, 5000):
            for j in range(count):
                file = root / f"example-{j:04}.txt"
                if not file.exists():
                    file.write_text("demo")
            ms, data = bench(lambda: list_dir(root, ctx))
            print(count, "files", ms, "ms to list", len(json.dumps(data).encode()), "listing bytes")
            ms, html = bench(output, 5)
            print(
                "workspace",
                ms,
                "ms to emit",
                len(html.encode()),
                "HTML bytes",
                "filename embedded",
                "example-0001.txt" in html,
            )
    finally:
        os.chdir(old)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pdb", type=Path)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as work:
        measure(Path(work), args.pdb)
