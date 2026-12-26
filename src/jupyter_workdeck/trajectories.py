"""Read bounded windows of complete frames, keeping coordinates in angstrom."""

from __future__ import annotations

import re
from collections import deque
from importlib import import_module

from .science import _cell_info, _with_cells
from .structures import (
    ELEMENTS,
    MAX_ATOMS,
    MAX_FRAMES,
    MAX_SAMPLES,
    determinant,
    number,
    read_pdb,
    read_vasp,
)

BINARY = {".xtc", ".trr", ".dcd"}
TEXT = {".gro", ".xyz", ".extxyz", ".lammpstrj", ".dump", ".lammpsdump"}
WINDOW = 12 * 1024**2


def _tail(path):
    size = path.stat().st_size
    with path.open("rb") as f:
        start = max(0, size - WINDOW)
        f.seek(start)
        raw = f.read(WINDOW)
    if start:
        raw = raw.partition(b"\n")[2]
    return raw.decode("utf8", "replace").splitlines(), bool(start)


class Window:
    def __init__(self, label, limited):
        self.label = label
        self.limited = limited
        self.samples = 0
        self.data = deque()

    def add(self, atoms, cell=None, pbc=None):
        if not 0 < len(atoms) <= MAX_ATOMS:
            raise ValueError("Invalid atom count.")
        if cell and abs(determinant(cell)) < 1e-10:
            cell = None
        self.data.append((atoms, cell, pbc if cell and pbc else [bool(cell)] * 3))
        self.samples += len(atoms)
        while len(self.data) > MAX_FRAMES or self.samples > MAX_SAMPLES:
            self.samples -= len(self.data.popleft()[0])
            self.limited = True

    def result(self):
        if not self.data:
            raise ValueError("No complete frames in the preview window.")
        frames, cells, flags = zip(*self.data)
        return _with_cells(self.label, list(frames), list(cells), list(flags), self.limited)


def _atoms(lines):
    atoms = []
    for row in lines:
        fields = row.split()
        if len(fields) < 4:
            raise ValueError("Incomplete atom record.")
        atoms.append([fields[0][:3].capitalize(), *[number(x) for x in fields[1:4]]])
    return atoms


def text_frames(path):
    lines, limited = _tail(path)
    gro = path.suffix.lower() == ".gro"
    if not gro and path.suffix.lower() not in {".xyz", ".extxyz"}:
        return dump(lines, limited)
    w = Window("GROMACS · GRO" if gro else "XYZ", limited)
    i = 1 if gro else 0
    while i < len(lines):
        s = lines[i].strip()
        if not s.isdigit() or len(s) > 7 or not 1 <= int(s) <= MAX_ATOMS:
            if s and not limited:
                raise ValueError("Expected an atom count.")
            i += 1
            continue
        count = int(s)
        if i + 2 + count > len(lines):
            w.limited = True
            break
        if gro:
            atoms = []
            for row in lines[i + 1 : i + 1 + count]:
                name = re.sub("[^A-Za-z]", "", row[10:15])
                element = name[:1].upper()
                if name[:2].capitalize() in {"Na", "Cl", "Mg", "Zn", "Fe"}:
                    element = name[:2].capitalize()
                atoms.append(
                    [
                        element if element in ELEMENTS else "X",
                        *[10 * number(row[k : k + 8]) for k in (20, 28, 36)],
                    ]
                )
            b = [10 * number(x) for x in lines[i + count + 1].split()]
            if len(b) == 3:
                b.extend([0] * 6)
            if len(b) != 9:
                raise ValueError("Invalid GRO box.")
            w.add(atoms, [[b[0], b[3], b[4]], [b[5], b[1], b[6]], [b[7], b[8], b[2]]])
            i += count + 3
        else:
            comment = lines[i + 1]
            if "Properties=" in comment and "Properties=species:S:1:pos:R:3" not in comment:
                raise ValueError("Unsupported extended XYZ column order.")
            cell, pbc = _cell_info(comment)
            w.add(_atoms(lines[i + 2 : i + count + 2]), cell, pbc)
            i += count + 2
    result = w.result()
    if gro:
        result["note"] = "Elements inferred from GRO atom names."
    return result


def dump(lines, limited):
    w = Window("LAMMPS dump", limited)
    for i, line in enumerate(lines):
        if not line.startswith("ITEM: TIMESTEP"):
            continue
        if i + 9 > len(lines):
            w.limited = True
            break
        n = int(lines[i + 3])
        if n < 1 or n > MAX_ATOMS or i + 9 + n > len(lines):
            w.limited = True
            break
        box = lines[i + 4].split()
        if "xy" in box or "abc" in box:
            raise ValueError("Only orthogonal LAMMPS dump cells are supported.")
        bounds = [list(map(number, r.split()[:2])) for r in lines[i + 5 : i + 8]]
        lengths = [b - a for a, b in bounds]
        keys = lines[i + 8].split()[2:]
        coords = next(
            (v for v in ("x y z", "xu yu zu", "xs ys zs") if all(k in keys for k in v.split())),
            None,
        )
        if not coords:
            raise ValueError("Missing dump coordinates.")
        rows = [row.split() for row in lines[i + 9 : i + 9 + n]]
        if "id" in keys:
            rows.sort(key=lambda r: int(r[keys.index("id")]))
        atoms = []
        for row in rows:
            symbol = row[keys.index("element")] if "element" in keys else "X"
            xyz = [number(row[keys.index(k)]) for k in coords.split()]
            if coords.startswith("xs"):
                xyz = [bounds[j][0] + lengths[j] * x for j, x in enumerate(xyz)]
            atoms.append([symbol[:3], *xyz])
        w.add(
            atoms,
            [[x if i == j else 0 for j in range(3)] for i, x in enumerate(lengths)],
            [k == "pp" for k in box[-3:]],
        )
    return {**w.result(), "note": "Assumes Å. Missing element labels appear as X."}


def binary_frames(path, topology=None):
    fmt = path.suffix[1:].upper()
    with path.open("rb") as stream:
        magic = stream.read(8)
    if (fmt == "DCD" and magic[4:] != b"CORD") or (
        fmt != "DCD" and int.from_bytes(magic[:4], "big") != {"XTC": 1995, "TRR": 1993}[fmt]
    ):
        raise ValueError("Invalid or incomplete trajectory header.")
    cls = getattr(import_module("mdtraj.formats"), fmt + "TrajectoryFile")
    with cls(str(path), "r") as f:
        first = f.read(n_frames=1)[0]
        if len(first) == 0 or not 0 < first.shape[1] <= MAX_ATOMS:
            raise ValueError("Invalid or oversized trajectory.")
        n = first.shape[1]
        size = len(f)
        start = max(0, size - min(MAX_FRAMES, MAX_SAMPLES // n))
        f.seek(start)
        batch = f.read(n_frames=size - start)
    names = ["X"] * n
    if topology:
        ref = text_frames(topology) if topology.suffix.lower() == ".gro" else read_pdb(topology)
        names = [a[0] for a in ref["frames"][0]]
        if len(names) != n:
            raise ValueError("Topology and trajectory atom counts differ.")
    w = Window(fmt, bool(start))
    scale = 1 if fmt == "DCD" else 10
    for i, coords in enumerate(batch[0]):
        cell = None
        if fmt != "DCD" and batch[3] is not None:
            cell = [[scale * number(str(x)) for x in v] for v in batch[3][i]]
        w.add(
            [[s, *[scale * number(str(x)) for x in v]] for s, v in zip(names, coords.tolist())],
            cell,
        )
    note = (
        "Labels from " + topology.name
        if topology
        else "Choose a matching GRO or PDB for element labels. Unassigned atoms appear as X."
    )
    return {**w.result(), "note": note, "frameOffset": start}


def output_frames(text, head, limited=False):
    """Use only blocks with known counts or an explicit end marker."""
    vasp = "TOTAL-FORCE" in text
    if not vasp and "ATOMIC_POSITIONS" not in text:
        return None
    w = Window("VASP · positions" if vasp else "Quantum ESPRESSO · positions", limited)
    lines = text.splitlines()
    count = re.search(r"(?:NIONS\s*=|number of atoms/cell\s*=)\s*(\d+)", head)
    n = int(count[1]) if count else 0
    if n > MAX_ATOMS:
        return None
    labels = []
    types = re.findall(r"VRHFIN\s*=\s*([A-Za-z]+)", head)
    nums = re.search(r"ions per type\s*=\s*([\d \t]+)", head)
    if nums and types:
        for symbol, num in zip(types, nums[1].split()):
            if int(num) + len(labels) > MAX_ATOMS:
                return None
            labels.extend([symbol[:3]] * int(num))
    cell = None
    for i, line in enumerate(lines):
        if "CELL_PARAMETERS" in line or "direct lattice vectors" in line:
            scale = 0.529177210903 if "bohr" in line.lower() else 1
            if "CELL_PARAMETERS" in line and "angstrom" not in line.lower() and scale == 1:
                cell = None
                continue
            cell = [[scale * number(x) for x in row.split()[:3]] for row in lines[i + 1 : i + 4]]
            if len(cell) != 3 or any(len(row) != 3 for row in cell):
                cell = None
        if vasp and "POSITION" in line and "TOTAL-FORCE" in line:
            atoms = []
            for row in lines[i + 2 : i + 2 + (n or MAX_ATOMS)]:
                fields = row.split()
                if len(fields) < 6:
                    break
                name = labels[len(atoms)] if len(labels) > len(atoms) else "X"
                atoms.append([name, *map(number, fields[:3])])
            end = i + 2 + len(atoms)
            if atoms and (len(atoms) == n or (not n and end < len(lines) and "---" in lines[end])):
                w.add(atoms, cell)
        elif not vasp and line.strip().startswith("ATOMIC_POSITIONS") and n and i + n < len(lines):
            mode = line.lower()
            if "angstrom" not in mode and "bohr" not in mode and not ("crystal" in mode and cell):
                continue
            atoms = _atoms(lines[i + 1 : i + n + 1])
            for atom in atoms:
                if "bohr" in mode:
                    atom[1:] = [x * 0.529177210903 for x in atom[1:]]
                elif "crystal" in mode and cell:
                    atom[1:] = [sum(atom[1 + j] * cell[j][k] for j in range(3)) for k in range(3)]
            w.add(atoms, cell)
    return w.result() if w.data else None


def xdat_tail(path):
    base = read_vasp(path)
    if not base["limited"]:
        return base
    lines, limited = _tail(path)
    names = [a[0] for a in base["frames"][0]]
    n = len(names)
    w = Window("XDATCAR", limited)
    cell = base["cell"]
    for i, line in enumerate(lines):
        if not line.strip().lower().startswith("direct configuration"):
            continue
        if i + n >= len(lines):
            w.limited = True
            break
        if i > 7 and len(lines[i - 6].split()) == 1 and len(lines[i - 5].split()) == 3:
            # Variable-cell files require the full per-frame header reader.
            return base
        atoms = []
        for name, row in zip(names, lines[i + 1 : i + n + 1]):
            xyz = list(map(number, row.split()[:3]))
            atoms.append([name, *[sum(xyz[j] * cell[j][k] for j in range(3)) for k in range(3)]])
        w.add(atoms, cell)
    return w.result() if w.data else base
