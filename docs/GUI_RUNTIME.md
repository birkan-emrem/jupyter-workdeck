# GUI runtime

The shared GUI runtime provides process identity, X displays, x11vnc/noVNC transport, private state, locking, environment preparation, viewer metadata, and diagnostics. Browser retains Firefox-specific lifecycle logic. Apps uses three dedicated layers.

## Linux prerequisites

For Apps, provide the program to run, Xvfb, xauth, xhost, Openbox, x11vnc with Unix socket support, and a noVNC installation including `core/rfb.js`. For Browser, provide Firefox as well. Include xprop, wmctrl, xdotool and xrandr for window management. On Debian-family hosts typical packages include `xvfb xauth x11-xserver-utils x11-utils openbox x11vnc novnc wmctrl xdotool`. A site administrator may provide these separately. Set `JUPYTER_WORKDECK_NOVNC_DIR` to the noVNC root in the server environment if detection fails.

```bash
python -m jupyter_workdeck apps doctor
python -m jupyter_workdeck browser check jupyter
x11vnc -help 2>&1 | grep -- -unixsock
```

Prerequisite checks alone cannot confirm a successful launch. Verify that X11 can create local sockets, that the temporary directory path is short and that the proxy supports WebSockets. The runtime starts Xvfb with cookie authentication and allows the current local Unix user. Other programs under the same account share that trust.

## Application supervisor

Every Apps session launches through a persistent supervisor. On Linux it enables child-subreaper behavior, tracks descendants carrying the Workdeck session marker, and also follows the subreaper process tree when procfs environment reads are restricted. It separates launcher exit from application exit, writes a heartbeat/state record, and owns application cleanup.

## Direct module backend

Lmod or Environment Modules is invoked through its machine-readable Python adapter in an isolated helper. Workdeck does not start a login shell or mutate Jupyter Server's environment. Environment deltas are cached privately using backend/module/base-environment identity.

## Native X11 registry

`python-xlib` reads top-level windows, PID/client-leader ownership, class/title, transient relationships, window type, mapping state, and absolute geometry. The registry is revisited throughout the session. Apps starts a private Openbox instance and verifies the EWMH supporting-window handshake before launching the application. `xprop`, `wmctrl`, `xdotool`, and `xrandr` are resolved from Jupyter's `PATH` or standard system directories, probed on the private display, and backed by Python-Xlib fallbacks where possible.

## Viewer geometry

The remote framebuffer stays stable. Apps exposes a role-aware application region containing primary, viewport, dialog, file-chooser, console, and auxiliary windows. The browser uses one explicit translate/scale transform and inverse pointer map to present either:

- Application view — the tracked region;
- Diagnostic view — the full framebuffer.

Fit, Crop to fill, 1:1, zoom, Apps Immersive view, pin resize, and Fullscreen are client-side operations. Only the explicit Resize remote desktop action mutates Xvfb. Apps fullscreen is owned by the outer notebook iframe through the parent bridge.

## Read-only status

Session list, status, diagnostics, and window-inventory reads refresh persisted facts only. They never invoke cleanup. Explicit Stop/Restart or supervisor/server lifecycle code performs termination.

## Notebook-host bridge

Inline Workdeck applications run inside `srcdoc` iframes. A small parent-page bridge performs operations that must be owned by the notebook document:

- Desktop requests insertion of a code cell through a supported notebook model adapter, with clipboard fallback;
- Apps requests fullscreen on its outer iframe and receives parent fullscreen-state notifications.

The bridge accepts messages only from Workdeck iframes already present in the document and limits actions by iframe kind. It does not execute inserted code and does not provide arbitrary parent-page scripting.

## Apps transport boundary

The default viewer uses the following path on local Linux and OOD.

```text
Xvfb → x11vnc → private Unix socket → authenticated Jupyter WebSocket → noVNC
```

Application view is a browser presentation of a server-reported application-window-group rectangle. Full desktop exposes the complete framebuffer for diagnostics. Workdeck coalesces stale pointer motion in the authenticated VNC bridge, starts with XDamage, and switches a session to polling only after a real incremental-frame probe fails.

The runtime keeps the viewer socket in an owner-only directory and scopes saved process identities to the host and available scheduler allocation identifiers. Automatic mode uses Jupyter locally as well. A server explicitly configured with `JUPYTER_WORKDECK_GUI_MODE=local` can use a separate loopback websockify bridge on an isolated personal machine. That bridge lacks Jupyter authentication. Never enable it on a shared host or forward the port. Recognized proxy environments force Jupyter mode.
