# Apps

Open **Apps → Add app**. Choose a suggestion or type an executable name, check the suggested name and press **Add app**. Workdeck validates automatically. A launcher points to a program already installed on the Jupyter host. In Open OnDemand this is the allocated host. Graphical sessions need Linux, X11 and a working viewer stack. Check the host with `python -m jupyter_workdeck apps doctor`.

## Choose a source

- **Jupyter host executable** suggests common desktop programs from the server PATH and simple Linux desktop entries. Entries requiring shell commands or extra options are skipped. Type an executable directly if it is missing.
- **Conda / Mamba / Micromamba** lists named environments when the manager reports them. Choose one to see executable suggestions from its bin directory. The list may include command-line programs. Choose a graphical application.
- **Environment modules** lists a bounded sample of names from MODULEPATH. Select or type trusted modules in load order, separated by commas. Workdeck resolves the chosen modules in an isolated process and suggests commands from added PATH directories. Hierarchical catalogs may need manual entry.
- **Custom executable** accepts an absolute path on the host. **Browse project** shows ordinary project files inside the workspace. Choose an executable. A file on the browser computer is only available if Jupyter can also see it.

Suggestions are optional and cached in short two-minute windows. **Rescan** refreshes suggestions. Use **Advanced settings** for the ID, arguments (one per line), icon text, working folder and graphics. Do not enter a shell command line in the executable field.

## Launch and organize

Click an icon to start the application or return to its running session. Right-click or choose the three dots to launch another instance, see details or mark a favorite. User entries also offer **Rename**, **Change icon**, **Edit settings**, **Duplicate** and **Remove from Workdeck**. Removal deletes the personal launcher only. Stop a running application separately. Site entries can be hidden and restored in **Hidden**. Favorites and hidden choices are local to the browser. Use search, the collection selector and Filters to narrow the list.

## Open a file

For a trusted program that takes a filename as an argument, enable **Show in Files → Open with**. Common viewers have this checked when added. Only enable this for programs you trust with this file type. Avoid shells and interpreters that may execute a file. External programs have your account permissions and can write to disk even if the Files panel is read-only.

Save edits, then right-click a file in **Files → Open with…**. Select a viewer. The server checks the path against the project and appends it as one argument to the registered launcher. Suggested matches are hints. Check **Always use this choice for this file type** before choosing to remember a launcher for this project in this browser. Check the same box and choose **Workdeck preview** to reset the normal double-click behavior. **Open preview tab** bypasses a saved choice once.

| Source | Example | Requirement |
| --- | --- | --- |
| Jupyter host | `xterm` | A graphical executable available to the server |
| Conda, Mamba or Micromamba | Environment `demo-tools` and command `spyder` | The environment manager and an existing environment with the program installed |
| Environment modules | Module `grace` and command `xmgrace` | An available module backend and the exact site module name |

Examples below show optional terminal commands for registering applications. Adapt the program and environment names to your host. See [GUI runtime](GUI_RUNTIME.md) for process supervision and viewer behavior.

## Start in a project folder

In Files, open the desired directory and choose **Apps in this folder** from the file-list menu. Select a registered program and choose **Launch**. Only applications configured to allow a working-directory override use the selected folder. Use **Clear** to return to the default. The folder is passed as a working directory, never as a shell command or a file argument.

For a new entry, type the executable first. Workdeck suggests an ID and title. You can edit either. Set **Start in selected folder** to **Allow folder from Files** to enable the override for that entry. Expand **Window and graphics settings** for placement and framebuffer options. Saving checks the executable automatically.

## Application and Full desktop views

A stable full X11 framebuffer remains connected to noVNC.

### Application

Workdeck continuously discovers the main managed window and related dialogs. The browser crops and scales that rectangle so the scientific application occupies the notebook output. Native application geometry and Xvfb resolution are not changed.

### Full desktop

Shows the complete X11 desktop. This is a diagnostic view, not an application-fitting mode. The application may appear small because the entire framebuffer is preserved. Use it when automatic identification is uncertain, when a dialog is outside the current region, or for troubleshooting.

### Viewer readiness

Application launch and noVNC transport have separate states. A program may be running while x11vnc is still becoming ready. Workdeck displays **Starting viewer…**, polls the specific session for a bounded period, and mounts noVNC automatically as soon as the server reports readiness. A successful application launch is never rendered as a viewer failure merely because the first response arrived before the transport was ready.

The session footer reports application state and viewer transport separately. `Viewer connected` is set only after noVNC emits its connection event. Reconnect rebuilds the transport without restarting the application.

### Immediate shell and availability checks

The Apps shell is rendered before catalog or session requests begin, so a large blank white output is not shown while Conda or CVMFS metadata is cold. Catalog and session requests run concurrently. Independent application availability checks also run with a small concurrency limit while existing Conda/module caches prevent duplicate work.

### Multi-window scientific applications

Application mode treats a scientific GUI as a verified window group rather than one largest window. Managed control panels, OpenGL viewports, and dialogs are included even when toolkits omit `_NET_WM_WINDOW_TYPE` or use different `WM_CLASS` values. The complete group is translated together to preserve relative placement. For VMD, `VMD Main` is preferred as the primary window and raised above its OpenGL viewport. Native windows are moved only when necessary and are never resized into notebook geometry.

### Capture and responsiveness

Capture `auto` starts every application with XDamage. Workdeck then requests real full and incremental frames through a loopback RFB client and produces a controlled X11 update. It keeps XDamage when an incremental rectangle is verified and restarts only that session's x11vnc process with polling when verification fails. Override this per application with `metadata.capture_mode` (`damage` or `poll`) or site-wide with `JUPYTER_WORKDECK_X11VNC_CAPTURE`.

The shared VNC bridge coalesces repeated pointer positions with an unchanged button mask to the newest position per 60 Hz frame. Button transitions, wheel input, and keyboard packets flush that newest position and remain immediate and ordered.

### Off-screen window containment

Some scientific applications restore coordinates from a previous display layout. Workdeck uses Python Xlib to move a verified main window fully inside the stable framebuffer without resizing it. Application-region diagnostics include `fully_visible`, `clipped`, and `visible_fraction`. When a window is larger than the framebuffer, Workdeck chooses the best visible origin and reports that complete containment was impossible.

Catalog entries without an explicit framebuffer size use `1440×900`. Explicit values remain unchanged. When `xrandr` is unavailable, Workdeck starts Xvfb at the exact requested dimensions instead of starting an oversized backing desktop that cannot be reduced.

### Presentation controls

- **Application** — normal fitted application-window-group source;
- **Full desktop** — complete-framebuffer diagnostic source inside Viewer tools;
- **Fit** — show the complete selected source;
- **Crop to fill** — intentionally crop edges to fill the panel;
- **1:1** — native remote pixels;
- **Zoom** — browser-side scaling;
- **Immersive view** — hide normal surrounding chrome while retaining a floating Exit/Stop surface;
- **Fullscreen** — fullscreen the outer notebook iframe through the parent bridge;
- **Resize remote desktop** — explicit advanced operation that changes Xvfb.

Escape exits Immersive view. Immersive and fullscreen modes retain **Exit immersive**, **Exit fullscreen**, and **Stop application** controls. Stop is also available from the normal session toolbar and Running Sessions cards.

Every new viewer begins in Fit. Workdeck does not repeatedly resize PyMOL, VMD, OVITO, VESTA, or XMGrace to match notebook geometry.

## Native X11 and viewer integration

The Xvfb, x11vnc, Workdeck VNC proxy and noVNC stack provides the following features.

- standard-location binary resolution plus per-display operational probes;
- a private Openbox configuration and verified EWMH handshake before application launch;
- role-aware window-group layout, containment, stacking, and focus verification;
- explicit GLX renderer and resolved graphics profile diagnostics;
- adaptive XDamage/polling capture and bounded pointer-motion queues;
- a shared Application-region transform for normal, immersive, and fullscreen presentation.

Application view still receives the stable full framebuffer and visually presents the tracked application region. Full desktop is exposed only as **Diagnostic view — complete X11 desktop**.

## Native X11 registry

On Linux, Workdeck uses `python-xlib` to read X11/EWMH/ICCCM state directly:

- `_NET_CLIENT_LIST_STACKING`;
- `WM_CLASS`;
- `_NET_WM_NAME` and `WM_NAME`;
- `_NET_WM_PID`;
- `WM_CLIENT_LEADER`;
- `WM_TRANSIENT_FOR`;
- `_NET_WM_WINDOW_TYPE`;
- mapped state and absolute geometry.

The registry continues running through status refreshes, so late windows and dialogs can be discovered after startup. `xprop` verifies EWMH state and inspects properties, `wmctrl` performs EWMH placement/activation where appropriate, `xdotool` performs verified focus and synthetic input, and Python Xlib remains the registry and fallback backend.

Inspect one session:

```bash
python -m jupyter_workdeck apps sessions
python -m jupyter_workdeck apps windows SESSION_ID
python -m jupyter_workdeck apps diagnostics SESSION_ID
```

## Conda examples

### VMD in `demo-tools`

```bash
python -m jupyter_workdeck apps add conda \
  --id vmd-demo-tools \
  --title VMD \
  --environment demo-tools \
  --command vmd \
  --category "Molecular Visualization" \
  --framebuffer-width 1440 \
  --framebuffer-height 900
```

### OVITO in `demo-tools`

```bash
python -m jupyter_workdeck apps add conda \
  --id ovito-demo-tools \
  --title OVITO \
  --environment demo-tools \
  --command ovito \
  --category "Materials Visualization" \
  --framebuffer-width 1440 \
  --framebuffer-height 900
```

Workdeck launches structured `conda run`; it does not activate an interactive shell.

## Environment modules

### Direct backend

Workdeck does not execute:

```text
bash -lc 'module load grace && xmgrace'
```

It detects a direct backend:

1. `LMOD_CMD` for Lmod;
2. `$MODULESHOME/bin/modulecmd` for Environment Modules;
3. `modulecmd` or `lmod` on `PATH`;
4. supported common installation paths.

It invokes:

```text
modulecmd python load ...
```

or the equivalent Lmod adapter inside `jupyter_workdeck.module_helper`, applies the generated environment in that isolated process, and returns the resulting environment to the launcher. The Jupyter Server environment is not mutated.

### Slow EESSI/CVMFS sites

For slow module initialization, set the following variables before starting Jupyter Server.

```bash
export JUPYTER_WORKDECK_MODULE_LOAD_TIMEOUT=120
export JUPYTER_WORKDECK_MODULE_CACHE_TTL=600
```

The module cache key includes backend identity, module names, `MODULEPATH`, loaded base modules, and relevant EESSI variables. Cache files are private under `~/.jupyter-workdeck/module-cache/`.

Check detection:

```bash
python -m jupyter_workdeck apps doctor
```

Look for `module_backend.available`, backend kind/path, timeout, TTL, and cache directory.

### VESTA

Use module and executable as separate fields:

```bash
python -m jupyter_workdeck apps add module \
  --id vesta-module \
  --title VESTA \
  --module vesta \
  --command VESTA \
  --category "Crystal Structure Visualization" \
  --framebuffer-width 1440 \
  --framebuffer-height 900
```

Some sites use lowercase `vesta`; use the executable exported by the module.

### XMGrace

```bash
python -m jupyter_workdeck apps add module \
  --id xmgrace-module \
  --title XMGrace \
  --module grace \
  --command xmgrace \
  --category Plotting \
  --framebuffer-width 1280 \
  --framebuffer-height 800
```

Repeat `--module` for dependency stacks. Modules are applied in the supplied order.

## Jupyter-host executable

```bash
python -m jupyter_workdeck apps add host \
  --id host-paraview \
  --title ParaView \
  --command paraview \
  --category "Scientific Visualization"
```

Commands and arguments remain structured. Shell operators, substitutions, pipes, and `module load ... && app` are not accepted.

## Graphics profiles

- `auto` — preserve host settings;
- `software` — force Mesa software rendering;
- `host` — use the allocated host graphics stack;
- `virtualgl` — launch through `vglrun`, failing clearly when unavailable.

GPU/VirtualGL use may require scheduler resources and site policy.

## Lifecycle states

- `starting` — supervisor/viewer/application initializing;
- `running` — one or more tracked GUI processes and viewer infrastructure available;
- `application-exited` — GUI ended; viewer may remain available for logs/restart;
- `viewer-degraded` — application processes survive but VNC/Xvfb path is unhealthy;
- `stopping` — explicit cleanup in progress;
- `cleanup-failed` — managed processes remain and state is preserved;
- `stopped` — verified cleanup complete;

A clean noVNC disconnect is not automatically labeled a connection failure. The frontend checks session state and distinguishes application exit from transport loss.

## Stop and restart

Stop signals the persistent supervisor, verifies marker-owned application descendants, then stops websockify/x11vnc, the window manager, and Xvfb. State is deleted only after cleanup is verified. Restart is blocked when stop is incomplete, preventing duplicate scientific applications.

## Catalog locations

Administrator catalogs:

```text
/etc/jupyter-workdeck/apps.d/*.json
```

User catalog:

```text
~/.jupyter-workdeck/apps/catalog.json
```
