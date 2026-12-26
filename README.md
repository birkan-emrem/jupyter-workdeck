# Jupyter Workdeck

**Launch desktop apps, browse the web and work with your files without leaving Jupyter.**

Workdeck opens a workspace inside a notebook cell. Read documentation in Firefox beside the code you’re editing, run a script in a terminal and watch its output update on a chart. When you need a specialized tool, open a project file in a graphical application.

The same two lines of Python work on your Linux machine or a remote server through Open OnDemand. [Apps](docs/APPS.md) and [Firefox](docs/BROWSER.md) run on the machine hosting Jupyter and require [Linux display tools](docs/GUI_RUNTIME.md).

[Install](#install-on-linux) · [Watch the tour](docs/media/tour.gif) · [Try the demo](examples/workdeck_demo.ipynb) · [Open OnDemand](docs/OOD.md) · [Documentation](#documentation)

![A Jupyter notebook cell running workspace() with quarterly visits and registrations plotted beside the project files](docs/media/notebook.png)

**Workdeck v1.0.0** opens the kernel’s working directory. Double-click a file to preview it, then Shift-click **Terminal** to put a shell beside it. Use **Commands** to find an action by name, or **Checkpoint** to save your layout, tabs and drafts.

## Install on Linux

### Already using JupyterLab?

With Git installed, run these commands in the Python environment that runs your local JupyterLab server. This installs the latest code from `main`.

```bash
python -m pip install git+https://github.com/birkan-emrem/jupyter-workdeck.git
python -m jupyter_workdeck config enable
python -m jupyter lab
```

Use the newly started server. Restarting a notebook kernel alone won’t load the extension. For **Open OnDemand**, follow the [site installation guide](docs/OOD.md) instead.

### Starting fresh with Conda?

```bash
conda create -n workdeck python=3.12 pip git -y
conda activate workdeck
python -m pip install "jupyterlab>=4.7.0,<5" "jupyter_server>=2.21.3,<3" \
    git+https://github.com/birkan-emrem/jupyter-workdeck.git
python -m jupyter_workdeck config enable
python -m jupyter lab
```

For other setups, see [Python venv](docs/INSTALLATION.md#python-venv), [source and examples](docs/INSTALLATION.md#source-and-examples), [optional features](docs/INSTALLATION.md#optional-features) or [installing a release wheel](docs/INSTALLATION.md#release-wheel) such as `jupyter_workdeck-1.0.0-py3-none-any.whl`.

### Open Workdeck

Create a Python notebook in the same environment and run this cell.

```python
from jupyter_workdeck import workspace

workspace()
```

## Try it with the examples

If you installed with pip directly from GitHub, run `git clone https://github.com/birkan-emrem/jupyter-workdeck.git` in a JupyterLab terminal to get the examples. Open [workdeck_demo.ipynb](examples/workdeck_demo.ipynb) in the repository’s `examples` folder and run its workspace cell. The example files are in the same folder.

1. Open [quarterly.csv](examples/quarterly.csv) and choose **Plot → Line**. Set X to `quarter`, Y to `visits` and the second series to `registrations` to recreate the chart above.
2. Open [survey.csv](examples/survey.csv) and choose **Missing**. The South region has no satisfaction score for 2024. Switch to **Raw** to check the original row.
3. Shift-click **Terminal** and run `head -n 6 survey.csv`. The table stays visible while you check the file.

| Check a dataset | Compare revisions |
| --- | --- |
| ![Survey data in the CSV viewer](docs/media/survey.png) | ![Differences between the survey and an edited copy](docs/media/compare.png) |
| Filter rows and inspect the missing score before plotting. | Select two files and choose **Compare selection** to see what changed. |
| **Explore a map** | **Inspect a structure** |
| ![Local GeoJSON map with sites, a route and a park](docs/media/map.png) | ![A repeated sheet of molybdenum disulfide in the structure viewer](docs/media/structure.png) |
| Select a feature in [places.geojson](examples/places.geojson) to see its properties. The geometry is drawn locally. | Open [MoS₂](examples/MoS2/MoS2.vasp), choose **Repeat** and set *a* and *b* to 6. Drag to rotate. |

These examples work with the base installation. For large files, check the preview’s sampling and truncation notices before interpreting a chart. See [file formats and limits](docs/EXPLORER.md).

## Work on your own project

The Files panel is **read-only by default** (`actions=False`, `editor=False`). To create folders, manage files and edit text in the current directory, use the following call.

```python
workspace("My Project", ".", actions=True, editor=True, height=650)
```

| Task | Where to start |
| --- | --- |
| Prepare a class or report | Open **Files → Templates** and choose Assignment, Report or Data analysis. With `watch=True` by default, the active folder refreshes automatically. |
| Review code | Use **Find**, inspect **Properties** or choose **Review changes** before saving. Local Git inspection is an optional extra. |
| Work in parallel | Switch between three independent shells. Right-click a shell to rename it. Use **Checkpoint** and reopen with the same project name, directory and Files permissions. |
| Launch a desktop program | Choose **Apps → Add app** and select an installed program, a Conda environment or a site module. Apps and managed Firefox need [Linux display tools](docs/GUI_RUNTIME.md). |
| Follow a long run | Use **Live** on supported files. Open **Monitor** for resources or set `monitor_cells=True` to record cell activity. On Slurm hosts, **Jobs** shows the queue and output. Set `jobs_control=True` to enable confirmed submission and cancellation. |

> **Before sharing a notebook** — Clear its outputs. Checkpoints may contain plaintext drafts. Use a trusted, single-user Jupyter server. Shells and apps run with your account permissions even when Files is read-only. [Security and privacy](docs/SECURITY.md)

## Compatibility

Workdeck targets **Linux** with JupyterLab 4 and Jupyter Server 2. The browser can run on a different device. Local testing covered Debian 13. The [CI workflow](.github/workflows/ci.yml) targets Ubuntu with Python 3.10, 3.11 and 3.12. Desktop apps, proxies and scheduler access depend on the host. For a managed deployment, run the [Open OnDemand checks](docs/OOD.md) on your site.

## Documentation

- [First session](docs/QUICKSTART.md) · [Workspace options](docs/API.md) · [Files and checkpoints](docs/WORKSPACE.md) · [Appearance](docs/STYLES.md) · [Pinned windows](docs/PINNED_WINDOWS.md)
- [Terminal](docs/TERMINAL.md) · [Apps](docs/APPS.md) · [Browser](docs/BROWSER.md) · [Monitor](docs/MONITOR.md)
- [Troubleshooting](docs/TROUBLESHOOTING.md) · [Testing](docs/TESTING.md) · [Contributing](CONTRIBUTING.md) · [MIT license](LICENSE)

Jupyter Workdeck is an independent extension.
