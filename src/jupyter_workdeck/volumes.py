"""First scalar field, capped sample for interactive sections and contours."""

from __future__ import annotations

import math
from importlib import import_module

from .structures import determinant, number, read_vasp

FIELDS = {"CHGCAR", "CHG", "PARCHG", "LOCPOT", "ELFCAR", "AECCAR0", "AECCAR1", "AECCAR2"}
MAX_GRID = 32_000_000


def supported(path):
    return path.name.upper().split(".")[0] in FIELDS or path.suffix.lower() in {
        ".cube",
        ".cub",
        ".xsf",
    }


def _line(f):
    b = f.readline(65537)
    if not b or len(b) > 65536:
        raise ValueError("Missing or oversized grid record.")
    return b.decode("ascii", "replace").split()


def _vasp(f, path):
    structure = read_vasp(path)
    atoms = structure["frames"][0]
    for _ in range(5):
        _line(f)
    if not all(x.isdigit() for x in _line(f)):
        _line(f)
    if _line(f)[0].lower().startswith("s"):
        _line(f)
    for _ in atoms:
        _line(f)
    dims = []
    for _ in range(20):
        dims = _line(f)
        if dims:
            break
    cell = structure["cell"]
    name = path.name.upper().split(".")[0]
    unit = {"LOCPOT": "eV", "ELFCAR": "dimensionless"}.get(name, "e/Å³")
    factor = 1 / abs(determinant(cell)) if unit == "e/Å³" else 1
    return name, list(map(int, dims)), cell, [0.0, 0.0, 0.0], atoms, "F", factor, unit


def _cube(f):
    _line(f)
    _line(f)
    meta = _line(f)
    n = int(meta[0])
    if not 0 <= n <= 100000 or len(meta) > 4 and int(meta[4]) != 1:
        raise ValueError("Only single-field cube files are supported.")
    vectors = [_line(f) for _ in range(3)]
    counts = [int(v[0]) for v in vectors]
    scale = 0.529177210903 if min(counts) > 0 else 1.0
    if min(counts) < 0 < max(counts):
        raise ValueError("Mixed cube units.")
    dims = list(map(abs, counts))
    cell = [[number(x) * scale * d for x in v[1:4]] for v, d in zip(vectors, dims)]
    origin = [scale * number(x) for x in meta[1:4]]
    atoms = []
    for _ in range(n):
        row = _line(f)
        atoms.append([row[0], *[scale * number(x) for x in row[2:5]]])
    return "Cube", dims, cell, origin, atoms, "C", 1, "file units"


def _xsf(f):
    for _ in range(100000):
        line = _line(f)
        if line and line[0].upper().startswith("BEGIN_DATAGRID_3D"):
            dims = list(map(int, _line(f)))
            origin = list(map(number, _line(f)))
            cell = [list(map(number, _line(f))) for _ in range(3)]
            return "XSF", dims, cell, origin, [], "F", 1.0, "file units"
    raise ValueError("No 3D grid found.")


def grid(path, level=None):
    np = import_module("numpy")
    if path.stat().st_size > 768 * 1024**2:
        raise ValueError("Volume limit is 768 MiB. Use the raw viewer or an external tool.")
    with path.open("rb") as f:
        ext = path.suffix.lower()
        info = (
            _cube(f) if ext in {".cub", ".cube"} else _xsf(f) if ext == ".xsf" else _vasp(f, path)
        )
        label, dims, cell, origin, atoms, order, scale, unit = info
        total = math.prod(dims)
        if len(dims) != 3 or min(dims) < 2 or total > MAX_GRID or abs(determinant(cell)) < 1e-12:
            raise ValueError("Expected three grid dimensions ≥2 and at most 32 million values.")
        data = np.empty(total, dtype="float32")
        used = 0
        while used < total:
            chunk = f.read(512 * 1024)
            if not chunk:
                raise ValueError("Grid data is incomplete.")
            if not chunk[-1:].isspace():
                pos = max(chunk.rfind(b" "), chunk.rfind(b"\n"), chunk.rfind(b"\t"))
                if pos >= 0 and f.tell() < path.stat().st_size:
                    f.seek(pos + 1 - len(chunk), 1)
                    chunk = chunk[: pos + 1]
            # Do not parse augmentation charges or later grids.
            parts = chunk.split()
            if not parts:
                continue
            block = np.asarray(
                [s.replace(b"D", b"E").replace(b"d", b"e") for s in parts[: total - used]],
                dtype="float32",
            )
            data[used : used + len(block)] = block
            used += len(block)
    axes = [np.linspace(0, d - 1, min(48, d)).round().astype(int) for d in dims]
    a = data.reshape(dims, order=order)[np.ix_(*axes)] * scale
    if not np.isfinite(a).all():
        raise ValueError("Nonfinite grid values.")
    lo, hi = float(a.min()), float(a.max())
    if level is not None:
        if not lo < level < hi:
            raise ValueError("Choose a level strictly between the sample minimum and maximum.")
        mesh = import_module("skimage.measure")
        verts, faces, _, _ = mesh.marching_cubes(a, level=level, allow_degenerate=False)
        if len(faces) > 40000:
            verts, faces, _, _ = mesh.marching_cubes(a, level=level, step_size=2)
        if len(faces) > 50000:
            raise ValueError("Surface is too dense. Choose another level.")
        pos = np.column_stack(
            [np.interp(verts[:, j], np.arange(len(axis)), axis) for j, axis in enumerate(axes)]
        )
        denom = np.array(dims) - (1 if label == "XSF" else 0)
        points = pos / denom @ np.asarray(cell) + np.array(origin)
        return {
            "vertices": points.round(6).tolist(),
            "faces": faces.tolist(),
            "atoms": atoms[:1000],
        }
    return {
        "label": label,
        "unit": unit,
        "shape": dims,
        "cell": cell,
        "origin": origin,
        "sample": list(a.shape),
        "axes": [v.tolist() for v in axes],
        "min": lo,
        "max": hi,
        "values": a.ravel().tolist(),
        "atoms": len(atoms),
    }
