# Browser

Open **Browser** in the workspace. Start Firefox on the Jupyter host or attach to a running session. Type a URL in the panel. Web pages load from the host’s network, subject to its network policy. A separate viewer tab still displays that remote session.

Workdeck manages one Firefox session per authenticated user. Opening a second view can show the same page. **Stop** and **Restart** affect all attached views. A kernel restart alone leaves server processes running.

## Viewer and diagnostics

Use Fit, Fill, 1:1, zoom or fullscreen to change the viewer. If a browser window is running but a page does not load, inspect navigation diagnostics before restarting Firefox. If the connection drops, reconnect the viewer.

In the Jupyter terminal check the Linux graphical runtime and session.

```bash
python -m jupyter_workdeck browser check jupyter
python -m jupyter_workdeck browser status
python -m jupyter_workdeck browser doctor jupyter
```

The server needs Firefox, a virtual X display, a compatible window manager, X11 tools, x11vnc and viewer assets. The proxy must carry authenticated WebSockets. Do not expose a VNC port to the public network. See [GUI runtime](GUI_RUNTIME.md) and [security](SECURITY.md).

Keep Firefox sandboxing enabled. The authenticated viewer is the default even on a local Linux workstation. Use an account with a private temporary directory and a working Unix socket filesystem. Stop a managed browser explicitly when finished.
