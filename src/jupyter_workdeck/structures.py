"""Dependency-free Cartesian structure readers for local previews.

Cells are row vectors in angstrom. All frames use Cartesian positions. PDB
alternate sites are retained and can be filtered interactively.
"""

from __future__ import annotations

import math
import re
from pathlib import Path
from typing import Any

MAX_ATOMS = 100_000
MAX_SAMPLES = 240_000
MAX_FRAMES = 60
MAX_STRUCTURE_BYTES = 32 * 1024**2
ELEMENTS = set(
    (
        "H He Li Be B C N O F Ne Na Mg Al Si P S Cl Ar K Ca Sc Ti V Cr Mn Fe Co Ni Cu Zn Ga Ge As Se Br Kr "
        "Rb Sr Y Zr Nb Mo Tc Ru Rh Pd Ag Cd In Sn Sb Te I Xe Cs Ba La Ce Pr Nd Pm Sm Eu Gd Tb Dy Ho Er Tm Yb Lu Hf Ta "
        "W Re Os Ir Pt Au Hg Tl Pb Bi Po At Rn Fr Ra Ac Th Pa U Np Pu Am Cm Bk Cf Es Fm Md No Lr Rf Db Sg Bh Hs Mt "
        "Ds Rg Cn Nh Fl Mc Lv Ts Og D T"
    ).split()
)


def number(value: str) -> float:
    x = float(value.replace("d", "e").replace("D", "E"))
    if not math.isfinite(x) or abs(x) > 1e12:
        raise ValueError("Invalid or out-of-range numeric value in structure.")
    return x


def _vector(line: str) -> list[float]:
    fields = line.split()
    if len(fields) < 3:
        raise ValueError("Expected three coordinates.")
    return [number(v) for v in fields[:3]]


def determinant(cell: list[list[float]]) -> float:
    a, b, c = cell
    return (
        a[0] * (b[1] * c[2] - b[2] * c[1])
        - a[1] * (b[0] * c[2] - b[2] * c[0])
        + a[2] * (b[0] * c[1] - b[1] * c[0])
    )


def _scaled_cell(
    rows: list[list[float]], scales: list[float]
) -> tuple[list[list[float]], list[float]]:
    volume = abs(determinant(rows))
    if volume <= 1e-14:
        raise ValueError("Degenerate lattice. Check the three cell vectors.")
    if len(scales) == 1 and scales[0] != 0:
        scale = scales[0]
        if scale < 0:
            scale = (abs(scale) / volume) ** (1 / 3)
        scales = [scale] * 3
    if len(scales) != 3 or min(scales) <= 0:
        raise ValueError("Expected one nonzero scale or three positive Cartesian scales.")
    cell = [[v * s for v, s in zip(row, scales)] for row in rows]
    if abs(determinant(cell)) < 1e-14:
        raise ValueError("The scaled cell is degenerate.")
    return cell, scales


def _clean(line: str) -> list[str]:
    return re.split(r"[!#]", line, 1)[0].split()


def _symbols(tokens: list[str], count: int) -> list[str]:
    if len(tokens) != count:
        raise ValueError("Species names and counts disagree.")
    symbols = []
    for token in tokens:
        name = token.split("_")[0].capitalize()
        symbols.append(name if name in ELEMENTS else "X")
    return symbols


def read_vasp(path: Path) -> dict[str, Any]:
    """POSCAR, CONTCAR, .vasp and XDATCAR with optional repeated headers. Never guess VASP 4 labels."""
    with path.open("rb") as stream:
        raw = stream.read(MAX_STRUCTURE_BYTES + 1)
    truncated = len(raw) > MAX_STRUCTURE_BYTES
    if truncated:
        raw = raw[:MAX_STRUCTURE_BYTES].rsplit(b"\n", 1)[0]
    lines = iter(raw.decode("utf-8-sig", "replace").splitlines())

    def nextline(what: str) -> str:
        line = next(lines, None)
        if line is None:
            raise ValueError("Incomplete structure. Expected " + what + ".")
        return line.strip()

    nextline("comment")

    def header():
        scale = [number(x) for x in _clean(nextline("scale"))]
        raw_cell = [_vector(nextline("lattice vector")) for _ in range(3)]
        cell, scales = _scaled_cell(raw_cell, scale)
        tokens = _clean(nextline("species or counts"))
        if not tokens:
            raise ValueError("Missing species or counts.")
        old_format = all(t.isdigit() for t in tokens)
        counts = tokens if old_format else _clean(nextline("species counts"))
        if not counts or len(counts) > 256 or not all(t.isdigit() for t in counts):
            raise ValueError("Species counts must be nonnegative integers.")
        numbers = [int(t) for t in counts]
        total = sum(numbers)
        if not 0 < total <= MAX_ATOMS:
            raise ValueError(f"VASP preview supports 1–{MAX_ATOMS:,} atoms.")
        symbols = ["X"] * len(numbers) if old_format else _symbols(tokens, len(numbers))
        species = [s for s, n in zip(symbols, numbers) for _ in range(n)]
        mode = nextline("coordinate mode")
        selective = mode.lower().startswith("s")
        if selective:
            mode = nextline("coordinate mode")
        return cell, scales, species, mode, selective

    cell, scales, species, mode, selective = header()
    total = len(species)
    cells = []
    trajectory = path.name.lower() == "xdatcar" or "configuration" in mode.lower()
    frames: list[list] = []
    limited = truncated
    while mode:
        if len(frames) >= MAX_FRAMES or (len(frames) + 1) * total > MAX_SAMPLES:
            limited = True
            break
        direct = mode.lower().startswith("d")
        if not direct and not mode.lower().startswith(("c", "k")):
            if frames:
                limited = True
                break
            raise ValueError("Expected Direct, Cartesian or K-point-style Cartesian coordinates.")
        atoms = []
        for symbol in species:
            row = next(lines, None)
            if row is None:
                if frames:
                    limited = True
                    break
                raise ValueError("Incomplete VASP position list.")
            xyz = _vector(row)
            if direct:
                point = [sum(xyz[j] * cell[j][k] for j in range(3)) for k in range(3)]
            else:
                point = [v * s for v, s in zip(xyz, scales)]
            if max(abs(x) for x in point) > 1e10:
                raise ValueError("Cartesian coordinates are outside the preview range.")
            atoms.append([symbol, *point])
        if len(atoms) != total:
            break
        frames.append(atoms)
        cells.append(cell)
        if not trajectory:
            break
        mode = next((line.strip() for line in lines if line.strip()), "")
        if mode and not re.match(r"^(direct|cartesian|k)\s*(?:configuration|$)", mode, re.I):
            try:
                cell, scales, new_species, mode, _ = header()
            except ValueError:
                limited = True
                break
            if new_species != species:
                limited = True
                break
    if not frames:
        raise ValueError("No complete VASP frames.")
    return {
        "view": "atoms",
        "label": "XDATCAR" if trajectory else "VASP",
        "frames": frames,
        "cell": cells[0],
        "cells": cells,
        "pbc": [True] * 3,
        "unit": "Å",
        "limited": limited,
        "selective": selective,
        "note": "Missing or unrecognized species shown as X." if "X" in species else "",
    }


def _crystal_record(line: str) -> list[list[float]] | None:
    try:
        a, b, c = [number(line[i : i + 9]) for i in (6, 15, 24)]
        alpha, beta, gamma = [math.radians(number(line[i : i + 7])) for i in (33, 40, 47)]
        if min(a, b, c) <= 0 or (a == b == c == 1):
            return None
        bx = b * math.cos(gamma)
        by = b * math.sin(gamma)
        cx = c * math.cos(beta)
        cy = c * (math.cos(alpha) - math.cos(beta) * math.cos(gamma)) / math.sin(gamma)
        cell = [[a, 0.0, 0.0], [bx, by, 0.0], [cx, cy, math.sqrt(c * c - cx * cx - cy * cy)]]
        return cell if abs(determinant(cell)) > 1e-12 else None
    except (ValueError, ZeroDivisionError):
        return None


def read_pdb(path: Path) -> dict[str, Any]:
    """Keep record identity, chain, alternate location and polymer trace metadata."""
    frames: list[list] = []
    metadata: list[list] = []
    atoms: list[list] = []
    sites: list[list] = []
    total = 0
    limited = False
    cell = None
    skipped = 0
    with path.open("rb") as stream:
        consumed = 0
        while True:
            data = stream.readline(4096)
            if not data:
                break
            consumed += len(data)
            if consumed > MAX_STRUCTURE_BYTES:
                limited = True
                break
            if len(data) == 4096 and not data.endswith(b"\n"):
                raise ValueError("Invalid PDB record length.")
            line = data.decode("ascii", "replace").rstrip("\r\n")
            if line.startswith("CRYST1") and cell is None:
                cell = _crystal_record(line)
            if line.startswith(("ENDMDL", "MODEL ")) and atoms:
                frames.append(atoms)
                metadata.append(sites)
                atoms = []
                sites = []
            if not line.startswith(("ATOM  ", "HETATM")):
                continue
            if len(frames) >= MAX_FRAMES or len(atoms) >= MAX_ATOMS or total >= MAX_SAMPLES:
                limited = True
                break
            if len(line) < 54:
                skipped += 1
                continue
            label = line[12:16].strip()
            element = line[76:78].strip().capitalize()
            if element not in ELEMENTS:
                guess = re.sub("[^A-Za-z]", "", line[12:14]).capitalize()
                element = guess if guess in ELEMENTS else (guess[:1] or "X")
            atoms.append([element, *[number(line[k : k + 8]) for k in (30, 38, 46)]])
            sites.append(
                [
                    line[21:22].strip(),
                    line[17:20].strip(),
                    line[22:27].strip(),
                    label,
                    line[16].strip(),
                    line.startswith("HETATM"),
                    line[6:11].strip(),
                ]
            )
            total += 1
    if atoms:
        frames.append(atoms)
        metadata.append(sites)
    if not frames:
        raise ValueError("No readable PDB atom records.")
    return {
        "view": "atoms",
        "label": "PDB",
        "frames": frames,
        "sites": metadata,
        "cell": cell,
        "pbc": [False] * 3,
        "unit": "Å",
        "limited": limited or skipped > 0,
        "note": f"{skipped} short records skipped." if skipped else "",
    }
