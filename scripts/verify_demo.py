"""Execute the shipped notebook and monitor lifecycle in an isolated IPython kernel."""

from __future__ import annotations

import os
from pathlib import Path
from tempfile import TemporaryDirectory

import nbformat
from ipykernel.inprocess.manager import InProcessKernelManager
from IPython.utils.capture import capture_output
from traitlets.config import Config


def run():
    from jupyter_workdeck import _monitor

    path = Path(__file__).resolve().parents[1] / "examples" / "workdeck_demo.ipynb"
    nb = nbformat.read(path, as_version=4)
    nbformat.validate(nb)
    commands = [c.source for c in nb.cells if c.cell_type == "code"]
    assert commands
    commands += [
        'workspace("My Project", ".", editor=True, actions=True, height=650, monitor_cells=True)',
        "answer = 7 * 13",
        "workspace(monitor_cells=False)",
    ]
    config = Config()
    config.HistoryManager.hist_file = ":memory:"
    manager = InProcessKernelManager(config=config)
    manager.start_kernel()
    try:
        for command in commands:
            with capture_output(display=True) as captured:
                result = manager.kernel.shell.run_cell(command, store_history=True)
            result.raise_error()
            if command == "answer = 7 * 13":
                assert _monitor.monitor_status()["total_events"] >= 1
            else:
                assert len(captured.outputs) == 1
                assert 'data-workdeck-kind="workspace"' in captured.outputs[0].data["text/html"]
        assert not _monitor.monitor_status()["enabled"]
        print("PASS demo, editing options and cell monitor lifecycle")
    finally:
        manager.shutdown_kernel()


if __name__ == "__main__":
    start = Path.cwd()
    with TemporaryDirectory() as folder:
        os.environ.update(HOME=folder, IPYTHONDIR=folder, JUPYTER_WORKDECK_HOME=folder)
        try:
            os.chdir(folder)
            run()
        finally:
            os.chdir(start)
