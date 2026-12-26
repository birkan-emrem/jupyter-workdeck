"""Time local Session Lens calls separately for new and shared directory scans."""

import argparse
import statistics
import tempfile
import time
from pathlib import Path

from jupyter_workdeck.resources import get_session_lens
from jupyter_workdeck.security import SecurityContext
from jupyter_workdeck.snapshots import invalidate
from jupyter_workdeck.terminal_sessions import start_terminal, stop_terminal


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--files", type=int, default=5000)
    args = parser.parse_args()
    if not 1 <= args.files <= 20000:
        parser.error("Choose between 1 and 20000 files.")
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        for i in range(args.files):
            (root / f"input{i:06d}").touch()
        ctx = SecurityContext(root)
        tid = start_terminal(root, shell="/bin/sh")["terminal_id"]
        try:

            def measure(fresh):
                if fresh:
                    invalidate(root)
                t0 = time.perf_counter_ns()
                result = get_session_lens(root, ctx)
                elapsed = (time.perf_counter_ns() - t0) / 1e6
                assert result["workspace"]["files"] >= min(args.files, 1000)
                return elapsed

            measure(True)
            fresh = []
            shared = []
            for _ in range(7):
                fresh.append(measure(True))
                if invalidate:
                    shared.append(measure(False))
            print("Files", args.files, "with one PTY, milliseconds, 7 runs")
            for label, values in [("Fresh scan", fresh), ("Immediate repeat", shared)]:
                if values:
                    print(label, round(statistics.median(values), 2), [round(v, 2) for v in values])
        finally:
            stop_terminal(tid, root)


if __name__ == "__main__":
    main()
