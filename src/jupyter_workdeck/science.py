"""Bounded file previews. Optional readers are imported only for matching formats."""

from __future__ import annotations

import io
import math
import re
import threading
from collections.abc import Callable
from importlib import import_module
from pathlib import Path
from typing import Any

from .security import detect_secrets
from .structures import (
    MAX_ATOMS,
    MAX_FRAMES,
    MAX_SAMPLES,
    MAX_STRUCTURE_BYTES,
    determinant,
    number,
    read_pdb,
    read_vasp,
)

MAX_TEXT = 2_000_000
_NUMBER = r"([-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:[dDeE][-+]?\d+)?)"
_DATA_LOCK = threading.Lock()
Preview = dict[str, Any]
_READERS: dict[str, Callable[[Path], Preview]] = {}


def reader(*extensions: str):
    def register(func):
        for extension in extensions:
            _READERS[extension] = func
        return func

    return register


def _float(value: str) -> float:
    x = float(value.replace("D", "e").replace("d", "e"))
    if not math.isfinite(x):
        raise ValueError("Non-finite number in scientific data.")
    return x


def _atom(element: str, values) -> list:
    if len(values) != 3:
        raise ValueError("Expected three Cartesian coordinates.")
    return [element.strip()[:3].capitalize(), *[_float(str(x)) for x in values]]


def _structure(label: str, frames: list, limited=False) -> Preview:
    if not frames or not frames[0]:
        raise ValueError("No atoms found.")
    return {"view": "atoms", "label": label, "frames": frames, "unit": "Å", "limited": limited}


def _cell_info(comment):
    lattice = re.search(r'\bLattice\s*=\s*"([^"]+)"', comment, re.I)
    if lattice is None:
        return None, [False] * 3
    vals = [number(x) for x in lattice[1].split()]
    if len(vals) != 9:
        raise ValueError("Invalid extended XYZ lattice.")
    cell = [vals[i : i + 3] for i in (0, 3, 6)]
    match = re.search(r'\bpbc\s*=\s*"([^"]+)"', comment, re.I)
    flags = match[1].lower().split() if match else ["t"] * 3
    if len(flags) != 3 or any(v not in ("t", "f", "true", "false", "1", "0") for v in flags):
        raise ValueError("Invalid periodic boundary flags.")
    return cell, [v in ("t", "true", "1") for v in flags]


def _with_cells(label, frames, cells, flags, limited):
    return {
        **_structure(label, frames, limited),
        "cell": cells[0],
        "pbc": flags[0],
        "cells": cells,
        "periodicity": flags,
    }


@reader(".xyz", ".extxyz")
def xyz(path: Path) -> Preview:
    frames: list[list] = []
    total = 0
    cells, flags = [], []
    limited = False
    with path.open("rb") as stream:

        def line(limit):
            chunk = stream.readline(limit + 1)
            if len(chunk) > limit:
                raise ValueError("XYZ line exceeds preview limit.")
            if stream.tell() > MAX_STRUCTURE_BYTES:
                return ""
            return chunk.decode("utf8", "replace")

        while True:
            header = line(512)
            if not header:
                limited = stream.tell() > MAX_STRUCTURE_BYTES
                break
            if not header.strip():
                continue
            count = int(header)
            if not 0 < count <= MAX_ATOMS:
                raise ValueError(f"XYZ preview supports 1–{MAX_ATOMS:,} atoms per frame.")
            if total + count > MAX_SAMPLES or len(frames) >= MAX_FRAMES:
                limited = True
                break
            comment = line(8192)
            if "Properties=" in comment and "Properties=species:S:1:pos:R:3" not in comment:
                raise ValueError("Unsupported extended XYZ column order.")
            cell, pbc = _cell_info(comment)
            atoms = []
            for _ in range(count):
                fields = line(4096).split()
                if len(fields) < 4:
                    if frames:
                        limited = True
                        break
                    raise ValueError("Incomplete XYZ frame or file exceeds 32 MiB.")
                atoms.append([fields[0][:3].capitalize(), *[number(x) for x in fields[1:4]]])
            if limited:
                break
            total += count
            frames.append(atoms)
            cells.append(cell)
            flags.append(pbc)
    return _with_cells("XYZ", frames, cells, flags, limited)


@reader(".pdb", ".ent")
def pdb(path: Path) -> Preview:
    return read_pdb(path)


@reader(".cif", "poscar", "contcar", ".vasp", "xdatcar", ".poscar", ".contcar", ".xdatcar")
def periodic(path: Path) -> Preview:
    if path.suffix.lower() != ".cif":
        return read_vasp(path)
    iread = import_module("ase.io").iread
    with path.open("rb") as handle:
        raw = handle.read(MAX_TEXT + 1)
    if len(raw) > MAX_TEXT:
        raise ValueError("CIF exceeds the 2 MB preview limit.")
    frames, cells, flags = [], [], []
    total = 0
    limited = False
    for atoms in iread(io.BytesIO(raw), format="cif", index=":"):
        if len(atoms) > MAX_ATOMS:
            raise ValueError("Too many atoms for a periodic preview.")
        total += len(atoms)
        if total > MAX_SAMPLES or len(frames) >= MAX_FRAMES:
            limited = True
            break
        frames.append(
            [
                _atom(symbol, xyz)
                for symbol, xyz in zip(atoms.get_chemical_symbols(), atoms.positions)
            ]
        )
        cell = [[number(str(v)) for v in row] for row in atoms.cell]
        cells.append(cell if abs(determinant(cell)) > 1e-12 else None)
        flags.append([bool(x) for x in atoms.pbc])
    return _with_cells("CIF", frames, cells, flags, limited)


@reader(".npy")
def array(path: Path) -> Preview:
    np = import_module("numpy")

    data = np.load(str(path), mmap_mode="r", allow_pickle=False)
    info = [["Array", str(data.shape), str(data.dtype)]]
    if data.dtype.kind in "biuf" and data.size:
        flat = data.ravel(order="K")
        sample = flat[:: max(1, math.ceil(flat.size / 800))][:800]
        series = [float(v) if math.isfinite(float(v)) else None for v in sample]
        return {
            "view": "plot",
            "label": "NumPy · " + str(data.shape) + " · " + str(data.dtype),
            "series": series,
            "unit": "Value",
            "limited": len(series) < data.size,
            "step": max(1, math.ceil(flat.size / 800)),
            "offset": 0,
        }
    return {"view": "table", "label": "NumPy", "rows": info}


@reader(".h5", ".hdf5", ".hdf")
def hdf(path: Path) -> Preview:
    h5py = import_module("h5py")

    rows = []

    def visit(name, item):
        if isinstance(item, h5py.Dataset):
            rows.append([name, str(item.shape), str(item.dtype)])
        else:
            rows.append([name, "Group", ""])
        if len(rows) >= 100:
            return True
        return None

    with _DATA_LOCK, h5py.File(path, "r") as handle:
        handle.visititems(visit)
    return {"view": "table", "label": "HDF5", "rows": rows, "limited": len(rows) >= 100}


@reader(".nc", ".nc4", ".netcdf")
def netcdf(path: Path) -> Preview:
    Dataset = import_module("netCDF4").Dataset
    with _DATA_LOCK, Dataset(str(path), "r") as handle:
        variables = handle.variables
        rows = [
            [name, str(var.shape), str(var.dtype)] for name, var in list(variables.items())[:100]
        ]
        return {
            "view": "table",
            "label": "NetCDF · root variables",
            "rows": rows,
            "limited": len(variables) > 100,
        }


@reader("outcar", "oszicar", ".log", ".out", ".pw", ".slurm", ".sbatch", ".scf")
def electronic(path: Path) -> Preview:
    size = path.stat().st_size
    with path.open("rb") as handle:
        handle.seek(max(0, size - MAX_TEXT))
        raw = handle.read(MAX_TEXT)
    if b"\x00" in raw:
        return {}
    text = raw.decode("utf-8", "replace")
    patterns = [
        (
            "Quantum ESPRESSO · total energy",
            "Ry",
            r"^[ \t]*(?:![ \t]*)?total energy\s*=\s*" + _NUMBER + r"\s*Ry",
        ),
        ("VASP · free energy", "eV", r"free\s+energy\s+TOTEN\s*=\s*" + _NUMBER),
        ("VASP · ionic free energy", "eV", r"^[ \t]*\d+\s+F=\s*" + _NUMBER),
        ("VASP · electronic iterations", "eV", r"^[ \t]*(?:DAV|RMM|CG):\s*\d+\s+" + _NUMBER),
        ("Quantum ESPRESSO · SCF accuracy", "Ry", r"estimated scf accuracy\s*<\s*" + _NUMBER),
        ("Quantum ESPRESSO · total force", "Ry/bohr", r"Total force\s*=\s*" + _NUMBER),
        ("CP2K · total energy","Ha",r"ENERGY\|[^\n]*?:\s*"+_NUMBER),
        ("ORCA · final single point energy","Ha",r"FINAL SINGLE POINT ENERGY\s+"+_NUMBER),
        ("Gaussian · SCF energy","Ha",r"SCF Done:\s*E\([^)]+\)\s*=\s*"+_NUMBER),
        ("GROMACS · potential energy","kJ/mol",r"^[ \t]*Potential Energy\s*=\s*"+_NUMBER),
        ("Training loss","",r"\b(?:train(?:ing)?[_ ]?)?loss\s*[:=]\s*"+_NUMBER),
        ("Validation loss","",r"\bval(?:idation)?[_ ]loss\s*[:=]\s*"+_NUMBER),
        ("Accuracy","",r"\b(?:acc|accuracy)\s*[:=]\s*"+_NUMBER),
        ("Residual","",r"\bresidual\s*[:=]\s*"+_NUMBER),
        ("VASP · energy without entropy", "eV", r"energy\s+without entropy\s*=\s*" + _NUMBER),
    ]
    traces = []
    for label, unit, pattern in patterns:
        values = re.findall(pattern, text, re.M | re.I)
        if values:
            traces.append(
                {
                    "view": "plot",
                    "label": label,
                    "unit": unit,
                    "series": [_float(i) for i in values[-2000:]],
                    "offset": max(1, len(values) - 1999),
                    "limited": len(values) > 2000 or size > MAX_TEXT,
                }
            )
    if traces:
        return {**traces[0], "traces": traces, "log": True}
    if "#SBATCH" in text:
        rows = []
        for line in text.splitlines():
            if line.lstrip().startswith("#SBATCH") and not detect_secrets(line):
                directive = line.split("#SBATCH", 1)[1].strip()
                if directive.startswith("--export"):
                    continue
                parts = re.split(r"[=\s]+", directive, maxsplit=1)
                rows.append([parts[0], parts[1][:250] if len(parts) > 1 else "On", ""])
                if len(rows) == 60:
                    break
        return {
            "view": "table",
            "label": "Slurm directives",
            "rows": rows,
            "limited": size > MAX_TEXT,
        }
    return {}


def scientific_preview(path: Path) -> Preview | None:
    handler = _READERS.get(path.name.lower()) or _READERS.get(path.suffix.lower())
    if not handler:
        return None
    try:
        result = handler(path)
    except ImportError as exc:
        result = {
            "view": "notice",
            "label": "Optional reader required",
            "message": f"Server import failed for {exc.name or handler.__name__}. Check System diagnostics → Check imports. Install or repair jupyter-workdeck[science] in the Jupyter server environment and open a fresh server session.",
        }
    except Exception as exc:
        result = {"view": "notice", "label": "Preview unavailable", "message": str(exc)[:250]}
    if not result:
        return None
    return {"kind": "science", "name": path.name, "size": path.stat().st_size, **result}
