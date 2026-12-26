# Installation

Workdeck runs in two processes. The kernel displays the workspace. Jupyter Server handles files, terminals and other host tools. The simplest setup uses the same Python environment for both. If you use separate environments, install the same Workdeck wheel in both and enable the extension in the server environment. Both processes need access to the project and Workdeck state directory.

## Linux hosts

Use Linux with JupyterLab 4 and Jupyter Server 2. The release test matrix covers Python 3.10 through 3.12. Choose an active Python version supported by your site and the readers you need. Use a single-user server, a shared project path and an account-private home visible to both processes. For a managed installation, use the [Open OnDemand guide](OOD.md).

## Local JupyterLab

From the directory containing the wheel, create a Python 3.10+ environment. The example uses a Linux shell.

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install "jupyterlab>=4.7.0,<5" "jupyter_server>=2.21.3,<3" ./jupyter_workdeck-1.0.0-py3-none-any.whl
python -m jupyter_workdeck config enable
python -m jupyter server extension list
python -m jupyter lab
```

Check that `jupyter_workdeck.server` is enabled and validates successfully. Open a notebook with the environment’s Python kernel and follow the [quickstart](QUICKSTART.md). If an existing server was already running, start a fresh server to pick up the extension.

## From the source archive

Extract the ZIP and open the directory containing `pyproject.toml`. Use `python -m pip install .` in an environment with JupyterLab, then enable and check the extension as above. The frontend is included. Node.js is needed only for frontend development.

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

For example, to work with spreadsheets, records and Parquet tables, install in the server environment.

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
