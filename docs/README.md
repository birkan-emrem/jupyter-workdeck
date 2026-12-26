# Jupyter Workdeck documentation

Workdeck opens a workspace inside a Jupyter notebook cell. You can inspect files, run a terminal, plot data and launch desktop apps on the machine that runs Jupyter.

[Project overview](../README.md) · [Watch the tour](media/tour.gif) · [First session](QUICKSTART.md) · [Troubleshooting](TROUBLESHOOTING.md)

## Get started

- **Local Linux** — [Install in an existing JupyterLab environment](INSTALLATION.md#install-from-github) or start fresh with [Conda](INSTALLATION.md#conda) or [Python venv](INSTALLATION.md#python-venv).
- **Open OnDemand** — [Install in the Jupyter server environment](OOD.md#install-in-the-server-environment), then start a new Jupyter session from the portal.

After installation, run this cell in a Python notebook.

```python
from jupyter_workdeck import workspace

workspace()
```

Double-click a file to preview it. Shift-click **Terminal** to open a shell beside it. Choose **Checkpoint** to remember the layout.

> **Files** starts in read-only mode. To edit text and manage files, use `workspace(actions=True, editor=True)`. Terminals and apps always run with your account permissions. [Review permissions and privacy](SECURITY.md).

## Try the examples

Open the [demo notebook](../examples/workdeck_demo.ipynb) in JupyterLab and run its workspace cell. If you need the files, follow [Try it with the examples](../README.md#try-it-with-the-examples).

| Open in Files | Try this |
| --- | --- |
| [quarterly.csv](../examples/quarterly.csv) | Choose **Plot → Line**. Plot visits against quarter and add registrations as a second series. |
| [survey.csv](../examples/survey.csv) | Filter for `South` and use **Missing** to find the year with no satisfaction score. |
| [places.geojson](../examples/places.geojson) | Select a point on the map and inspect its attributes. |
| [MoS2/layer.xyz](../examples/MoS2/layer.xyz) | Rotate the structure, then choose **Raw** to inspect its coordinates. |

## Find a guide

### Files, terminals and apps

- [Files and editing](WORKSPACE.md#file-management) — Find uploads, show hidden files, move selections and review changes before saving.
- [Terminal](TERMINAL.md) — Run separate shells, reconnect to a session or stop a process.
- [Desktop apps](APPS.md#choose-a-source) — Launch an installed program from the Jupyter host, a Conda environment or a site module.
- [Browser](BROWSER.md) — Open Firefox on the Jupyter host and reconnect to a running session.

Apps and Firefox require [Linux display tools](GUI_RUNTIME.md#linux-prerequisites) on the Jupyter host.

### Data and visualization

- [Tables and plots](EXPLORER.md#tables-and-plots) — Filter rows, inspect statistics, compare series and check sampling limits.
- [Documents, maps and media](EXPLORER.md#documents-trees-and-media) — Preview documents, browse structured data and inspect geographic features.
- [Large files and live updates](EXPLORER.md#large-files-and-live-updates) — Jump to a line, switch to raw text or hex, and follow a growing log.
- [Code, comparisons and Git](EXPLORER.md#code-comparisons-and-git) — Navigate code and compare files or folders.
- [Scientific previews](WORKSPACE.md#scientific-previews) — Inspect structures and measurements. See [calculations and trajectories](EXPLORER.md#calculations-and-trajectories) for live frames, energy plots and volumetric data.

Check [optional features](INSTALLATION.md#optional-features) to see which readers each format needs.

### Workspace and appearance

- [Notebook API](API.md) — Choose a project folder and look up every `workspace()` argument.
- [Navigation and commands](WORKSPACE.md#navigate) — Split panes, switch tools and find keyboard shortcuts.
- [Save and resume](WORKSPACE.md#save-and-resume) — Restore tabs and drafts. Use **Save** to write edits to the original file.
- [Appearance](STYLES.md) · [Pinned windows](PINNED_WINDOWS.md) · [Reusable layouts](WORKSPACE.md#file-views-and-reusable-layouts)

### Monitoring and remote computing

- [Monitor](MONITOR.md) — Check host resources and optionally record notebook cell activity.
- [Slurm jobs](WORKSPACE.md#jobs) — Inspect the queue, follow output and review job controls on supported hosts.
- [Session reports](SESSION_REPORT.md) — Export a Markdown summary and review it for private information before sharing.
- [Open OnDemand](OOD.md) — Check the proxy configuration and [test a new allocation](OOD.md#check-a-new-allocation).

## Get help

If the workspace fails to load or a reader is missing, [check the Jupyter server first](TROUBLESHOOTING.md#check-the-server-first). For a reproducible bug, use the [bug report checklist](../.github/ISSUE_TEMPLATE/bug_report.md). Follow the [private reporting instructions](../.github/SECURITY.md) for security issues.

## Contribute and maintain

- [Contributing](../CONTRIBUTING.md) · [Architecture](ARCHITECTURE.md) · [Frontend contract](FRONTEND_CONTRACT.md)
- [Automated tests](TESTING.md) · [Manual acceptance checklist](MANUAL_TEST_20_STEPS.md) · [Release procedure](RELEASE_PROCESS.md)
- [Security and privacy](SECURITY.md) · [Threat model](THREAT_MODEL.md)
