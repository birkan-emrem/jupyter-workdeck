"""On-demand diagnostics. Do not query GPUs, run batch jobs or return environment dumps."""

from __future__ import annotations

import importlib.metadata
import json
import os
import platform
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path
from typing import Any

from .constants import VERSION

_PACKAGES = (
    "numpy",
    "scipy",
    "ase",
    "h5py",
    "netCDF4",
    "matplotlib",
    "psutil",
    "python-xlib",
    "openpyxl",
    "xlrd",
    "defusedxml",
    "PyYAML",
    "pyarrow",
    "scikit-image",
    "mdtraj",
    "dulwich",
)
_TOOLS = (
    "squeue",
    "sacct",
    "sbatch",
    "scancel",
    "Xvfb",
    "xauth",
    "xhost",
    "openbox",
    "x11vnc",
    "xdotool",
    "wmctrl",
    "firefox",
    "nvidia-smi",
    "xpu-smi",
)
_GATE = threading.Lock()


def package_versions() -> list[str]:
    """Report metadata collisions without importing optional packages."""
    try:
        return sorted(
            {str(d.version) for d in importlib.metadata.distributions(name="jupyter-workdeck")}
        )
    except (ValueError, OSError, TypeError):
        return []


def identity() -> dict[str, Any]:
    packages = {}
    for name in _PACKAGES:
        try:
            packages[name] = importlib.metadata.version(name)
        except (importlib.metadata.PackageNotFoundError, OSError, ValueError):
            packages[name] = ""
    return {
        "python": sys.executable,
        "version": platform.python_version(),
        "host": socket.gethostname(),
        "prefix": sys.prefix,
        "workdeck": VERSION,
        "metadata": package_versions(),
        "packages": packages,
    }


# Keep the server process free of partly imported native dependencies.
_CHECK = r"""
import importlib, json, sys
if sys.path and sys.path[0]=='': sys.path.pop(0)
checks={'openpyxl':('openpyxl','load_workbook'),'xlrd':('xlrd','open_workbook'),
        'defusedxml':('defusedxml.ElementTree','fromstring'),'PyYAML':('yaml','safe_load'),
        'pyarrow':('pyarrow.parquet','ParquetFile'),'mdtraj':('mdtraj.formats','XTCTrajectoryFile'),
        'scikit-image':('skimage.measure','marching_cubes'),'dulwich':('dulwich.repo','Repo'),
        'numpy':('numpy','array'),'scipy':('scipy.integrate','trapezoid'),
        'ase':('ase.io','iread'),'h5py':('h5py','File'),'netCDF4':('netCDF4','Dataset'),
        'matplotlib':('matplotlib','use'),'psutil':('psutil','virtual_memory'),'python-xlib':('Xlib.display','Display')}
results={}
for package,(module,attribute) in checks.items():
    try:
        m=importlib.import_module(module)
        getattr(m,attribute)
        results[package]={'ok':True,'location':getattr(m,'__file__','') or ''}
    except Exception as exc:
        results[package]={'ok':False,'error':(type(exc).__name__+' · '+str(exc))[:320]}
print(json.dumps(results))
"""


def inspect_server(root: Path, *, probe: bool = False) -> dict:
    server = identity()
    loaded = {}
    for name in ("numpy", "scipy", "scipy.integrate", "ase", "ase.io", "h5py", "netCDF4"):
        if name in sys.modules:
            loaded[name] = getattr(sys.modules[name], "__file__", None) or "No module file"
    data: dict[str, Any] = {
        "ok": True,
        "server": server,
        "loaded": loaded,
        "commands": {name: shutil.which(name) or "" for name in _TOOLS},
        "root": str(root),
        "readable": os.access(root, os.R_OK),
        "writable": os.access(root, os.W_OK),
        "timestamp": time.time(),
        "imports": {},
    }
    if not probe:
        return data
    if not _GATE.acquire(blocking=False):
        raise RuntimeError("An import check is already running. Try again shortly.")
    try:
        with tempfile.TemporaryDirectory() as work:
            env = {
                **os.environ,
                "MPLCONFIGDIR": work,
                "MPLBACKEND": "Agg",
                "OPENBLAS_NUM_THREADS": "1",
                "OMP_NUM_THREADS": "1",
                "MKL_NUM_THREADS": "1",
                "PYTHONDONTWRITEBYTECODE": "1",
            }
            proc = subprocess.run(
                [sys.executable, "-c", _CHECK],
                cwd=work,
                env=env,
                capture_output=True,
                text=True,
                timeout=35,
                check=False,
            )
            if proc.returncode or not proc.stdout.strip():
                raise RuntimeError(
                    "The isolated import check failed. Check the server Python and package installation."
                )
            data["imports"] = json.loads(proc.stdout.strip().splitlines()[-1])
    except subprocess.TimeoutExpired as e:
        raise RuntimeError(
            "The import check exceeded 35 seconds. The server remains available."
        ) from e
    finally:
        _GATE.release()
    return data
