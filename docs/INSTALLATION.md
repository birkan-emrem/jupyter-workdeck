# Installation

Workdeck runs in two processes. The kernel displays the workspace. Jupyter Server handles files, terminals and other host tools. The simplest setup uses the same Python environment for both. If you use separate environments, install the same Workdeck build in both and enable the extension in the server environment. Both processes need access to the project and Workdeck state directory.

## Linux hosts

Use Linux with JupyterLab 4 and Jupyter Server 2. The release test matrix covers Python 3.10 through 3.12. Choose an active Python version supported by your site and the readers you need. Use a single-user server, a shared project path and an account-private home visible to both processes. For a managed installation, use the [Open OnDemand guide](OOD.md).

## Local JupyterLab

Choose one installation method below. If you already have JupyterLab, activate its environment and go straight to [Install from GitHub](#install-from-github). To start fresh, choose either venv or Conda.

### Python venv

Run these commands in your project directory. Install Git first if you plan to use the GitHub commands.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install "jupyterlab>=4.7.0,<5" "jupyter_server>=2.21.3,<3"
```

### Conda

```bash
conda create -n workdeck python=3.12 pip git -y
conda activate workdeck
python -m pip install "jupyterlab>=4.7.0,<5" "jupyter_server>=2.21.3,<3"
```

### Install from GitHub

With Git available, pip can install the latest code from `main` directly. For a repeatable installation, append `@` and a full commit ID to the URL. To include extra readers, use the [optional features](#optional-features) command instead.

```bash
python -m pip install git+https://github.com/birkan-emrem/jupyter-workdeck.git
```

Then [enable Workdeck and start JupyterLab](#enable-workdeck-and-start-jupyterlab).

### Source and examples

Choose this method to keep the example notebooks, datasets and source code on your machine.

```bash
git clone https://github.com/birkan-emrem/jupyter-workdeck.git
cd jupyter-workdeck
python -m pip install .
```

If you downloaded the source ZIP, extract it, open the folder containing `pyproject.toml` and run only `python -m pip install .`. The frontend is included. Node.js is needed only for frontend development.

Continue with [the startup commands](#enable-workdeck-and-start-jupyterlab) from the repository directory to see the `examples` folder in JupyterLab.

### Release wheel

If you have the wheel, run this command from the folder containing it. This method works without Git.

```bash
python -m pip install ./jupyter_workdeck-1.0.0-py3-none-any.whl
```

### Enable Workdeck and start JupyterLab

After installing Workdeck, run these commands in the same environment from the directory you want to open.

```bash
python -m jupyter_workdeck config enable
python -m jupyter server extension list
python -m jupyter lab
```

Check that `jupyter_workdeck.server` is enabled and validates successfully. Open a notebook with the environment’s Python kernel and follow the [quickstart](QUICKSTART.md). If an existing server was already running, start a fresh server to pick up the extension.

## Optional features

Choose the extras you need. The base install has no spreadsheet, trajectory or numerical library requirement. Add the extras to the wheel filename in quotes, or to `.` when installing from source.

| Extra | Packages or capabilities |
| --- | --- |
| `office` | openpyxl, xlrd and defusedxml for workbooks and document text |
| `structured` | Safe YAML and XML tree loaders |
| `data` | NumPy, Parquet, HDF5 and NetCDF |
| `git` | Read-only local Git inspection with Dulwich |
| `science` | ASE, NumPy, HDF5 and NetCDF |
| `trajectories` | MDTraj and NumPy for XTC, TRR and DCD |
| `volumes` | NumPy and scikit-image for sections and surfaces |
| `resources` | psutil for additional process metrics |

To install all optional readers, Git inspection and resource metrics directly from GitHub, run this in the server environment.

```bash
python -m pip install "jupyter-workdeck[office,structured,data,git,science,trajectories,volumes,resources] @ git+https://github.com/birkan-emrem/jupyter-workdeck.git"
```

Keep only the names you need inside the brackets. For a local checkout, the equivalent command for spreadsheets, structured records and Parquet tables is `python -m pip install ".[office,structured,data]"`. After installation, [enable Workdeck and start JupyterLab](#enable-workdeck-and-start-jupyterlab).

With a wheel, install the same three extras as follows.

```bash
python -m pip install "./jupyter_workdeck-1.0.0-py3-none-any.whl[office,structured,data]"
```

For the full set of file readers, Git and optional resource metrics, use the following command.

```bash
python -m pip install "./jupyter_workdeck-1.0.0-py3-none-any.whl[office,structured,data,git,science,trajectories,volumes,resources]"
```

See [Explore files](EXPLORER.md) for precise file limits. Native libraries can have platform-specific requirements.


- For ASE, NumPy, HDF5, NetCDF and psutil, run `python -m pip install ".[science,resources]"` in the extracted source directory. With the wheel, use `python -m pip install "./jupyter_workdeck-1.0.0-py3-none-any.whl[science,resources]"`. Install readers in the **server** environment.
- XYZ, PDB and common VASP structure previews have built-in readers. The [workspace guide](WORKSPACE.md) lists limits.
- Terminals need a POSIX PTY. GUI tools need Linux, X11 utilities, a viewer stack and the target application. See [Apps](APPS.md) and [Browser](BROWSER.md).
- Jobs requires Slurm client commands configured on the server host. Local file browsing and editing work independently of Slurm.

Run `python -m jupyter_workdeck config diagnose --check-imports` to check actual reader imports. For shared servers, follow [Open OnDemand](OOD.md).

## Disable

Run `python -m jupyter_workdeck config disable` in the server environment. Include `--user` if the registration is in your user configuration. This affects future server starts. Back up drafts before removing any local state.
