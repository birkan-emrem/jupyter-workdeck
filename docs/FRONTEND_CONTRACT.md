# Frontend contract

## Versioned notebook panels

The server ships allowlisted assets at a versioned path. The notebook keeps the loader and per-panel configuration. `workspace.js` owns the two-pane layout and checkpoint protocol. It keeps existing frames connected. `editor_state.js` owns draft generations, `science_view.js` draws file previews and `panel_api.js` implements Jobs and workspace requests. `terminal.js` and `terminal.css` are loaded from package resources for standalone and managed output. The editor integration remains in Desktop. Restore requires matching kernel and server releases.

This contract applies to **Workdeck v1.0.0**.

All Workdeck interfaces consume the same design manifest and shared shell. The shell applies `data-workdeck-style`, `data-workdeck-appearance`, and `data-workdeck-density` to application roots and pinned frames.

Application clients must use `WorkdeckShell.resolveBaseUrl()`, `resolveUrl()`, `apiUrl()`, or `websocketUrl()` for server endpoints. Direct root-relative `/workdeck/...` concatenation is not permitted because Jupyter and Open OnDemand may mount the server below a prefix.

Authenticated fetch requests must preserve same-origin credentials, report explicit error states, and clean up observers, timers, viewers, and terminal sessions. Desktop and Terminal requests carry audience- and scope-bound capabilities; frontends must not reuse a Desktop capability for Terminal actions. Browser and Apps viewer WebSockets use the authenticated Jupyter session, owner checks, and proxy-aware origin validation. Frontends must not add viewer credentials to query strings or custom WebSocket subprotocols.

Desktop preserves stable right-pane content during filtering and Find operations. Session Export opens its result in a right-pane preview tab. File revisions are opaque strings: JavaScript may store and return them but must not parse timestamps, sizes, or hashes. Normal Save writes directly; Review changes is an optional diff companion using the same conflict check. Insert actions must use the parent notebook bridge or an explicit clipboard fallback; direct CodeMirror DOM mutation is forbidden. Filesystem names, paths, and result objects must remain data: they may not be interpolated into executable event-handler source.

Terminal keeps ANSI palette selection separate from shell design, bundles its renderer locally, and uses a persistent authenticated WebSocket for ordered PTY input/output. Live Style, Appearance, Density, and Palette changes must update the existing xterm instance in place. They must not replace the `#screen` node, rerender the application root, restart the PTY, or discard terminal output.

Browser and Apps keep noVNC lifecycle code separate from visual selectors and share `WorkdeckViewerGeometry` for viewport calculations. Browser notebook outputs are viewers of one managed Firefox session per authenticated user. A new Browser output must not create another managed Firefox process unless the user explicitly selects Restart. Browser clients must distinguish navigation failures from viewer failures and preserve a reported running session after a recoverable navigation error.

## Desktop action boundary

Desktop keeps server action names in one `ACTIONS` registry. Call sites use constants such as `api(ACTIONS.LIST, ...)`, and `normalizeAction()` rejects values outside the registry before a request is sent.

Current action identifiers are:

```text
backups
delete
diff_backup
duplicate
list
mkdir
preview
preview_save
properties
read
rename
restore_backup
search
session
session_export
snippet
touch
write
```

Pinned windows must be created only through `WorkdeckPin.mount()` and the matching `workdeck_pin.css` namespace. Application-specific pin implementations are not allowed. Unpin must preserve the existing iframe and provide an inline re-pin control. The pin manager must notify the embedded application of the actual pinned state.

Apps Fit, Crop to fill, 1:1, zoom, Immersive view, pin resizing, and Fullscreen are presentation-only operations. They must not call the remote resize endpoint. Apps fullscreen must request the outer notebook iframe through the parent bridge and retain reachable Exit and Stop controls. Remote framebuffer mutation is allowed only from the explicit Resize remote desktop action or a deliberate restart request. Stop and restart must mark viewer disconnects intentional, prevent duplicate controls, and preserve cleanup-failed sessions.


Apps background polling must request session status only. It must not call catalog refresh, show the global busy overlay, replace the library grid, or remount a running viewer. Every newly opened Apps session starts in Fit.


## Apps catalog editor serialization

The Add app form captures its manifest before disabling inputs. Submit validates first and saves only the validated values. A failed check keeps the form open. Discovery is optional. File launching needs a current desktop capability, an authorized project file and an app that accepts files.

## Apps application-region contract

Apps offers Application and Desktop views over one persistent noVNC connection. Application view may translate and scale the canvas only when the server reports an available `application_region`; otherwise Desktop remains active. Region updates must not remount the viewer. Pointer input must continue through the same noVNC surface. A normal `application-exited` state must not be rendered as a generic connection failure, while `viewer-degraded` must preserve the surviving application session and offer reconnect/diagnostics.

## Apps viewer-readiness contract

Application lifecycle and viewer transport are independent. A running Jupyter-mode session retains `direct-novnc` metadata while `viewer_state` is `starting`. The frontend displays a starting state, polls the specific session for a bounded period, and mounts automatically when `viewer_available` becomes true. It must not pass a successful launch message into the connection-failure component or claim the viewer is connected before noVNC emits `connect`. Browser and Apps inherit the same authenticated VNC WebSocket bridge implementation.

## Notebook-host bridge contract

The parent notebook page may expose only narrow Workdeck bridge operations. An insertion request is accepted only from an existing Desktop iframe and can insert a code cell through a supported notebook model API or return a clipboard/unavailable result. A fullscreen request is accepted only from an existing Apps or Browser iframe and toggles fullscreen on that iframe. The bridge must not execute snippets, expose arbitrary notebook commands, or trust a message source that is not an attached Workdeck iframe.

Pinned state is dynamic. `WorkdeckPin` sends `jupyter-workdeck-pin-state` after mount and unpin; Desktop must suppress Focus pane only while that state is true.

The trash and restore endpoints support soft deletion and undo.

## File transfers and monitoring

Desktop adds `changes` and `download` to the file read scope. The `transfer` and `upload` operations require the file actions scope. Navigation generations discard late responses. A change to a file on disk must leave an unsaved draft intact. Directory updates must preserve scroll position and selection without reconstructing the viewer or terminal.
