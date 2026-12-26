# Jupyter Workdeck 1.0.0

Workdeck brings files, data exploration, code editing, terminals, applications and monitoring into one notebook workspace. Use `from jupyter_workdeck import workspace` and call `workspace()`. The Files panel opens the current directory with file edits and file actions off by default. Choose Commands to find a tool or Shift-click a second tool for a split view.

## Highlights

- Explore tables, workbooks and arrays with filters, missing-value inspection, summaries, plots and CSV export.
- Open Markdown, document text, structured records, media and interactive GeoJSON. Switch to a text or hex view when a reader does not fit the file.
- Navigate large text files, search pages and follow live logs. Compare files or folders and overlay compatible columns.
- Use project templates and reusable layouts. Navigate code, complete local identifiers and inspect a trusted Git checkout.
- Use three shell slots and add applications from installed programs, Conda environments or site modules. Start compatible applications in the current folder. Slurm controls appear on hosts with the scheduler client.
- Inspect recognized calculation outputs, trajectory frames and sampled scalar fields. Use optional packages only where needed.

## Supported hosts

Use a dedicated Linux Jupyter server on your own machine or through Open OnDemand. The release checks target Python 3.10, 3.11 and 3.12 with JupyterLab 4 and Jupyter Server 2. Native macOS and Windows support is deferred. Slurm, graphics, site modules and additional readers depend on the host.

## Reliability and account safety

- Terminal output can recover from a brief HTTP interruption. Input is never automatically replayed on an ambiguous response.
- The default graphical viewer uses Jupyter authentication and a private Unix socket. Shared hosts need compatible X11 tools. Check the [GUI requirements](docs/GUI_RUNTIME.md) first.
- Recovery records stay out of ordinary file transfers. Restoring to a different filename preserves any existing destination.
- A shell, GUI application or job acts as your account. Clear notebook outputs and review drafts before sharing.

## Installation

The wheel contains the Python package, Jupyter Server extension and browser assets. The repository ZIP includes documentation, test fixtures, CI configuration and the output-free [example notebook](examples/workdeck_demo.ipynb). The source distribution is available for Python packaging.

Use Python 3.10 or later, IPython 8 or later and Jupyter Server 2 or later. A POSIX host is required for PTY shells. Apps and Browser require a configured Linux graphical runtime. The supported readers and sample limits are documented in the [file guide](docs/EXPLORER.md).

See [local installation](docs/INSTALLATION.md), [Open OnDemand](docs/OOD.md), [trust boundaries](docs/SECURITY.md) and [release checks](docs/RELEASE_PROCESS.md).
