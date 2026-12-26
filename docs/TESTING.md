# Testing

Start with the [development setup](../CONTRIBUTING.md). Run from the repository root. Tests use temporary projects. Keep personal notebooks and live workloads separate.

## Automated checks

```bash
python -m pytest -ra
npm test
npm run lint:frontend
npm audit --audit=true
python scripts/check_vendor.py
ruff check .
pyright
bandit -r src/jupyter_workdeck -c pyproject.toml -ll
python scripts/release_audit.py --quick
```

The Python suite is organized under `tests/files`, `tests/workspace`, `tests/terminal`, `tests/gui`, `tests/ui`, `tests/server`, `tests/packaging` and `tests/integration`. A skipped native integration test means the host has not verified that feature. The Linux native test needs Xvfb, xauth, xhost, Openbox, x11vnc, xprop, wmctrl, xdotool and permission to create local display sockets. The launcher tests exercise a real subprocess with isolated Conda and module command fixtures.

## Notebook and browser checks

On a POSIX host, install development tools in an isolated environment.

```bash
python -m pip install jupyterlab requests playwright websockets
python -m playwright install chromium
python scripts/verify_demo.py
python scripts/verify_single_workspace.py --base-url /
python scripts/verify_launcher.py --base-url /
python scripts/verify_launcher.py --base-url /node/demo/8874/
python scripts/verify_commands.py
python scripts/verify_files.py
python scripts/verify_workspace.py
python scripts/verify_terminal.py
python scripts/verify_notebook.py
python scripts/verify_jobs.py
python scripts/verify_recovery.py
python scripts/verify_science.py
python scripts/verify_explorer.py
```

`verify_demo.py` runs the example in an in-process IPython kernel. `verify_notebook.py` checks a signed, stored output and a JupyterLab upload in Chromium. The other browser scripts mount real workspace output on a local authenticated Jupyter server. These scripts use isolated scheduler commands and never submit to a cluster.

The default server base path resembles a proxied installation. Repeat with `--base-url /` for a local path. Use `--chromium /path/to/chromium` for an existing browser. A base path test cannot verify site authentication, a real proxy or the scheduler.

`verify_terminal.py` measures 40 individual keypresses per transport from keydown to the xterm DOM update. It verifies rapid ordered input and forces HTTP fallback in a separate page. Report both median and p95 with the host and browser.

For the viewer protocol test, install noVNC separately and pass the directory containing `core/rfb.js` to `python scripts/verify_viewers.py --novnc DIRECTORY`. It uses a local framebuffer fixture. Native GUI acceptance requires a graphical host. For file timings, use `python scripts/measure_listing.py` and `python scripts/measure_workspace.py --files 5000`.

Complete the [manual checklist](MANUAL_TEST_20_STEPS.md) on the intended platforms.

## File explorer qualification

Install the optional readers from the [installation guide](INSTALLATION.md) for full coverage. Run `python -m pytest tests/files/test_explorer.py` for data, documents, path boundaries, trajectories and grids. The browser test uses a fictional survey, an incomplete XYZ append, a changing large log and local project templates. When available it also exercises Git, Excel and isosurfaces. Use `WORKDECK_NO_SCHEDULER=1 python scripts/verify_explorer.py --base-url /` to verify a local layout without Slurm.

## Release environments

Run `WORKDECK_REQUIRE_X11=1 python -m pytest -ra tests/integration/test_x11_integration.py` on a Linux host with the [native prerequisites](GUI_RUNTIME.md). Missing tools fail this check. Also test a real local program and a managed browser through the actual proxy. When the site uses Conda or Modules, test one launch from each available source and verify cleanup. See the [allocation checklist](OOD.md).

Linux CI covers Python 3.10–3.12. The installed-wheel browser job runs separately from the editable checkout tests. Optional portability checks run only on a manual workflow dispatch. They do not establish native macOS or Windows support.
