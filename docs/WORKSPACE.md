# Workspace guide

## Open a project

```python
from jupyter_workdeck import workspace

workspace()
```

With no arguments, Workdeck opens **My Project** in the current directory. For `workspace("Analysis", ".")` the first argument names the checkpoint. The second selects a folder relative to the Python working directory, or an absolute folder visible to both Jupyter Server and the kernel. A fresh workspace opens Files. Opening a terminal starts a shell under the Jupyter account. Returning to a layout with a visible terminal reconnects to the shell or starts a new one if it has expired.

| Option | Default | Effect |
| --- | --- | --- |
| `editor` | `False` | Edit supported text files and keep unsaved drafts in the checkpoint |
| `actions` | `False` | Create, rename, duplicate, delete and restore files |
| `jobs_control` | `False` | Review and confirm Slurm submissions or cancellations |
| `monitor_cells` | `False` | Enable IPython cell activity tracking for this root |
| `height` | `760` | Output height in pixels |
| `watch` | `True` | Check the current Files directory and tab signatures automatically |
| `refresh` | `5` | Files refresh interval in seconds, minimum three |
| `style`, `appearance`, `density` | `"auto"` | Follow shared interface preferences |
| `pin` | `False` | Use the standard Workdeck pinned window options |
| `pin_id` | derived from the project key | Distinguish pinned windows |

**Use this in a trusted, single-user Jupyter server.** The Files permissions apply to file operations in the Files panel. An account shell can modify anything your user can modify. Avoid sharing notebooks with live outputs or access tokens.

## Navigate

- Select a tool to open it in the first pane. Shift-click a different tool to open it in the second. Use the layout buttons to stack panes, place them side by side, swap them or return to one pane.
- Drag the separator or focus it and use the arrow keys. The divider travels from 25% to 75%. Stacked panes work well in narrower notebooks.
- Alt+Shift+1 through Alt+Shift+8 select Files, Terminal, Shell 2, Shell 3, Apps, Browser, Jobs and Monitor in order. A browser or operating system may reserve a shortcut.
- Switching tabs keeps the tool mounted. On narrow terminals, **Tools** holds appearance, file tracking and connection controls. **Stop** terminates the selected shell for every attached view.

### Commands

Open **Commands** or press Ctrl+Shift+P. Choose Files, Terminal, Workspace, View or System. Type anywhere in the search field to search all commands. Use the up and down arrows and Enter to select a result. Escape clears a search, returns one level or closes the menu. Backspace in an empty field goes back.

Right-click a shell icon to rename it directly, or choose **Terminal → Rename shell** and select the shell. **View → Appearance** opens the Files theme selector. File creation commands appear only with file actions enabled. **Workspace → Restore checkpoint** asks before reopening the latest saved workspace. Save edits and wait for pending changes first. There is no history of earlier revisions.

### File management

The top-left button collapses the navigation rail. Below 601 CSS pixels, Files and Preview alternate to keep the viewer usable. Select **Files** to return to the directory. The square-corners button requests fullscreen where the browser allows it.

| Task | Action |
| --- | --- |
| See a new upload | Return to the notebook or use the circular arrow. Workdeck checks the active directory every five seconds by default. Change the interval with `refresh=10` or turn off automatic checks with `watch=False`. |
| Show dotfiles | Use the eye button or Ctrl+H with file-list focus. A browser can reserve this shortcut. Hidden files are a visibility preference. Sensitive paths and recovery files have separate access checks. |
| Select entries | Click, Ctrl/Cmd-click, Shift-click or Ctrl/Cmd+A in the list. Selection applies to the current filtered page. |
| Copy or move | Use the menu or Ctrl/Cmd+C, X and V. Paste into another directory. Open drafts must be saved or closed before a move. |
| Transfer to this computer | Choose **Download selection**. Multiple items and folders use ZIP. Folder transfers include ordinary dotfiles and reject protected descendants and symbolic links. |
| Transfer to the server | Use Upload or drop individual files into Files. Enable `actions=True`. Existing names are preserved. |
| Remember a folder | Use the bookmark icon. Open the menu or Quick to return. Bookmarks and recent items are local to the browser and workspace root. |
| Open a shell | Select a folder and click the terminal icon or choose **Open terminal here**. With no folder selected, the current folder is used. |
| Handle an outside edit | **Reload** reads the latest clean file. A changed dirty editor offers **Review** and protects against outdated writes. **Dismiss** hides the current notification. |

Listings contain up to 2,000 entries per page. The filter applies to that page. Use Search for a wider query. The server compares inode, size and nanosecond modification time for open files. This is a lightweight change indicator. The editor uses a separate content revision when saving. The watch can miss a change that preserves all three metadata fields. Visibility on network filesystems also depends on the site's metadata caches.

File actions require `actions=True`. An upload is limited to 16 MiB per file. A selection allows 100 items, 2,500 total entries, 64 MiB uncompressed for download and 512 MiB for a copy or move. Cut requires the same filesystem and exclusive rename support. Workdeck prechecks destinations, but a batch can complete only partly if the filesystem changes during transfer. Check the message and both directories before retrying. Copies are private to the account and do not preserve ACLs or extended attributes. Use the site transfer tools for larger or metadata-sensitive transfers.

### Terminal and system tools

Double-click a shell name to rename it. Open **Tools** to change font size or follow the working directory. Following is opt-in and limited to the Files root. Shell directory reporting depends on host process support. The environment label starts with the launch environment. Bash can update it on a compatible prompt. Other shells and customized prompts can leave the label unchanged. Use **Find** for text in retained terminal scrollback.

**System** compares the kernel and server interpreter paths and versions and displays detected commands. **Check imports** starts a fresh process with the server interpreter. It checks actual imported attributes, including ASE and SciPy reader dependencies. A package already loaded in the running server can differ from a fresh process. Open a new server after repairing it.

## Save and resume

A **Checkpoint** saves shell names, font sizes, rail state, layout, selected folder, open file tabs, draft text, current Apps session ID where available and monitor interval. It never writes the draft to its source file. Changes schedule a checkpoint after a short pause. Wait for the checkpoint number in the footer before leaving. A forced close during a pending request can lose the latest edits. Use **Save** or **Review changes** in Files to write a file.

Reopen with the same account, canonical root, name, `editor` and `actions` settings. Different file access modes have separate checkpoints. The current cell determines job control permission. When two windows edit a checkpoint concurrently the first successful revision wins. The second shows a conflict. Keep it open and copy its local edits somewhere safe before reloading. A changed disk file retains the restored draft and blocks an outdated save. If the file cannot be reopened, Workdeck attempts to recover the draft in an untitled buffer.

If a checkpoint is unreadable, **Open without checkpoints** starts a temporary layout and leaves the original intact. Save your changes to files before leaving.

Checkpoints use private JSON files under `~/.jupyter-workdeck/workspaces/`, or the configured `JUPYTER_WORKDECK_HOME`. Drafts are plaintext. Each checkpoint holds at most 32 tabs, 1,000,000 UTF-8 bytes per draft and 5,000,000 bytes for the serialized checkpoint including escaping. A failed oversized checkpoint leaves the saved checkpoint intact. Save or close files and checkpoint again. To remove an old checkpoint after closing all its views, identify it by its stored folder and tabs, back up any drafts you need and remove only that account's selected file.

A shell lives in the server process. A server restart, allocation ending, cleanup or explicit Stop ends it. All projects share the server-wide terminal limit. Reattaching can display up to 16,384 characters of recent output from memory. It cannot reconstruct an interactive application's complete screen. Multiple views share input and window size. Prefer a single controlling view. GUI sessions depend on their host processes. Workdeck does not checkpoint running Python objects, browser page contents, GPU state or remote jobs.

## File views and reusable layouts

Open the [file explorer guide](EXPLORER.md) for tables, plots, documents, maps, file and folder comparison, Git, code tools, trajectories and volumes.

Use **Commands → Workspace → Workspace settings → Save reusable layout** to remember a panel arrangement in this browser. In another workspace choose **Apply reusable layout**. Only the tool selection, split, ratio and rail preference are shared. Tabs and drafts remain in the project checkpoint.

## Jobs

The Jobs entry appears when the server finds `squeue` on its executable path. A configured Slurm installation is required to retrieve a real queue.


```python
from jupyter_workdeck import workspace

workspace("Analysis", ".", jobs_control=True)
```

The queue uses `squeue --me`. Filter it by running or pending state, job ID, name or partition. **History** requests ended jobs from the last 24 hours for the server user with `sacct` when available. Up to 500 records are shown. The regular queue refresh does not query accounting. The active queue displays up to 2,500 rows. The allocation clock uses the server timestamp and reported job end time. Treat it as an estimate. A missing end time displays a dash.

The output viewer retries while a file is missing, filters the visible tail and lets you disable auto-scroll. Select Pause to stop following. The host allocation comes from `SLURM_*` environment variables. Host CPU and memory percentages, when available, include other processes. The queue interval is at least ten seconds. Follow polls every four seconds while visible and shows up to 120 lines from the last 64 KiB. **Output** suggests the default file name. Enter the actual project-relative path if the script selects a different destination.

**Sample GPU** runs one local `nvidia-smi` query or, when that command is absent, `xpu-smi stats` for the selected device. These readings belong to the Jupyter host. They can perturb a measurement. There is no background GPU sampling.

Queue inspection is available with the default settings. To submit or cancel, enable `jobs_control=True` as shown above. Select an existing UTF-8 `.sbatch`, `.slurm` or `.sh` file below the root. A shebang is required. Review the complete script and the working directory. Workdeck passes the confirmed bytes to `sbatch --parsable` on standard input, with the project root as the working directory. Relative paths and the default job name can differ from submitting a filename interactively. The script runs with your normal scheduler privileges. Only use trusted scripts.

A one-use confirmation expires after 60 seconds. A script change or a job disappearing from the user's queue invalidates the action. Cancellation checks the selected numeric job ID or numeric array task again. Cancelling an entire array ID can affect all its tasks. A timeout may leave the scheduler outcome unknown. Check the queue before retrying.

## Scientific previews

| Data | Display | Limits |
| --- | --- | --- |
| XYZ, supported extended XYZ, PDB models | Native readers, model playback and PDB site filters | 12 MiB recent XYZ window, 32 MiB PDB read cap, 100,000 atoms per frame, 60 frames, 240,000 positions total |
| POSCAR, CONTCAR, XDATCAR, .vasp | Native Cartesian and direct coordinates, selective flags accepted, repeated headers supported | Same structure limits. Missing VASP 4 symbols are shown as X. |
| CIF | ASE reader with cell vectors | Science extra, 2 MB source cap plus structure limits |
| QE and VASP output | Recognized energy, force or iteration records, series selector and Live | Last 2 MB, up to 2,000 samples per series |
| ZIP, TAR, TAR.GZ and TGZ | Filterable member names and sizes, no extraction | 32 MiB source and TAR expansion limit, 2 MiB ZIP index, first 2,000 entries. Hidden or sensitive names are omitted. |
| Slurm scripts | Selected directives | Up to 60 entries, export directives omitted |
| NumPy .npy | Numeric sample or shape and type | Science extra, up to 800 sampled values, pickles disabled |
| HDF5 and NetCDF | Shapes, types and selected numeric samples | Science extra, up to 100 entries, root variables only for NetCDF |

Drag the structure to rotate. Shift-drag to pan and scroll to zoom. Arrow keys rotate, plus and minus zoom and Home resets the view. Choose Ball & stick, Space fill or Wireframe. PDB files also offer a chain-colored trace joining nearby Cα or phosphorus sites. To examine alternate positions, choose a specific alternate letter under Filters. Blank sites remain visible. The default all-sites view can show multiple positions for one atom. The trace is an approximation and does not model secondary structure.

**Repeat** sets the displayed lattice repetitions, from 1 to 16 on each axis within 100,000 displayed atoms. **Top** and **Side** use Cartesian axes. **Wrap** moves coordinates into the periodic cell. Colored axes show the displayed box. The numerical lattice lengths and volume refer to the original cell. Teal half-bonds show estimated connections crossing the outer boundary. For PDB files a CRYST1 cell is a geometric reference. Workdeck applies no crystal symmetry or periodic bonding to a PDB file. For a slab stored as VASP, ensure adequate vacuum or disable periodic links.

Click two atoms to measure a distance or three to measure an angle centered on the second. Measurements use the displayed positions in ångströms, including chosen replicas. Select a neighboring replica for a boundary-crossing measurement. There is no implicit minimum-image correction. Labels are limited to 400 atoms. **PNG** exports the current view and marks, up to 4096 pixels per side. WebGL2 runs on the browser device. Canvas uses a simplified representation and may reduce detail temporarily during rotation.

Bonds use approximate element radii, tighter metal pair thresholds and a bounded spatial search. The optional maximum bond length can only reduce the cutoff. Estimates can miss or add neighbors in dense, skewed or unusual structures. The viewer reports bounded searches and partial input. Use dedicated analysis tools to validate geometry and connectivity.

For output charts, move the pointer or press left and right to inspect values. **Live** follows changes to the active log with automatic file checks enabled. Retained samples count matching records in the scanned tail. The latest change is the difference of the two newest values in that series. A plotted trend does not establish convergence. Preview trusted files only, especially with third-party binary readers.

Install optional readers in the **server** environment. From the extracted source use `python -m pip install ".[science,resources]"`. The basic workspace, built-in readers and queue interface work without the science extra.
