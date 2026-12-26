# Architecture

## From a notebook cell to a panel

1. `panels.workspace` validates options and resolves a project directory in the kernel. It creates a project identity and separate grants for the workspace, Files, Jobs and each shell slot.
2. `assets.py` builds a small HTML loader and per-panel payloads. Versioned scripts and styles come from the authenticated Jupyter server. A saved output includes project data and grants. Clear it before sharing.
3. `frontend/workspace.js` mounts tools on demand and owns layout, commands and checkpoint coordination. Browsing files does not require starting a shell or GUI process.
4. `server.py` registers routes under the server’s Jupyter base URL. It checks request data and permissions before dispatching to feature modules. Blocking host operations belong outside the event loop.

## Ownership and persistence

| Component | State and lifetime |
| --- | --- |
| `workspaces.py` | Account-local checkpoint with revision checks, bounded drafts, tab and layout information |
| `operations.py`, `transfers.py`, `tree.py` | Project files, editing revisions, transfers and recovery indexes |
| `_storage.py` | Private JSON writes using a unique temporary file and atomic replacement |
| `terminal_sessions.py` | Server-owned PTYs with bounded replay and a cursor for each attached viewer |
| `_monitor.py`, `events.py` | Kernel hooks and activity summaries scoped to the project root |
| `apps_catalog.py`, `apps_runtime.py`, `browser_runtime.py` | Host applications, catalogs and managed graphical processes |
| `slurm.py` | Scheduler observations and explicit, confirmed control requests |

The kernel, server and browser can have different lifetimes. A checkpoint cannot recreate a process. Reader dependencies and host commands must be available where Jupyter Server runs. See the [security model](SECURITY.md), [GUI runtime](GUI_RUNTIME.md) and [frontend contract](FRONTEND_CONTRACT.md).

## File viewers

The existing authenticated preview endpoint dispatches explorer requests through `inspector.py`. It checks paths and chooses a bounded representation. `paging.py` handles navigation, `documents.py` handles records and Office files, `datasets.py` builds table samples and `comparisons.py` handles read-only comparisons. `science.py`, `structures.py`, `trajectories.py`, `calculation_logs.py` and `volumes.py` own domain formats. Optional readers import their dependencies on demand.

The Files panel loads the explorer modules with the same versioned asset set as the desktop. `explorer.js` handles view state, `explorer_data.js` handles table calculations and charts, `explorer_spatial.js` draws geographic and volume data and `explorer_tools.js` provides comparison and editor controls. New viewers should reuse the existing permission checks and avoid putting sampled data in checkpoints.
