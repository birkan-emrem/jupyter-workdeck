# Troubleshooting

## Check the server first

Run these commands in a terminal using the Python that launches Jupyter.

```bash
python -c "import sys, jupyter_workdeck as wd; print(sys.executable, wd.__version__, wd.__file__)"
python -m jupyter server extension list
python -m jupyter_workdeck config diagnose --check-imports
```

Compare the interpreter and package version with the notebook. In **Commands → System**, use **Check imports** for an independent server process. Inspect diagnostic output for sensitive values before sharing.

| Symptom | What to check |
| --- | --- |
| Python cannot import Workdeck | Confirm the selected kernel has the package. Print `sys.executable` in the notebook. |
| Missing stylesheet, script or HTTP 404 | Check extension validation and the Jupyter base URL. Start a fresh server after enabling the extension. On OOD you can use a second session if permitted. |
| Blank or inactive output | Run the cell yourself in a trusted notebook. Check browser errors and whether scripts are allowed. |
| A new file is missing | Check the root and filter, then refresh Files. Hidden entries are off by default. Check page limits and `watch`. |
| Change was rejected | Review the current disk file and draft. Keep a copy of unsaved text before reloading. Check permissions and the selected project root. |
| A reader is missing despite a successful install | Check imports in the server Python. Package metadata can exist even when a dependency fails to import. Check the failing module before changing packages. |
| Slow shell | Inspect WebSocket status or HTTP fallback in [Terminal](TERMINAL.md). |
| Apps or Browser cannot connect | Run the [Apps](APPS.md) or [Browser](BROWSER.md) checks. Verify Linux X11, viewer assets, origin rules and WebSockets. |
| Empty queue | Run `squeue --me` on the server host. History also needs `sacct`. After a timeout, check the actual queue before submitting again. |
| Checkpoint conflict | Another view may have saved first. Preserve drafts before reloading. Check name, directory and Files options. |

When optional components are unavailable, start with `workspace()` and test Files. Include the operating system, Python, JupyterLab and Workdeck versions and a minimal reproducible example when reporting a problem. Remove tokens, account names and private paths.
