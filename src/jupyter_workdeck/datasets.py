"""Small, JSON-safe samples for the Files panel. Never evaluate input."""

from __future__ import annotations

import csv
import io
import json
import math
import re
from collections import Counter, deque
from importlib import import_module

from .science import _DATA_LOCK, MAX_TEXT
from .security import detect_secrets

ROWS = 2000
COLS = 64
CELL_BUDGET = 48000
TEXT_BUDGET = 900000
DELIMITED = {".csv", ".tsv", ".tab", ".xvg", ".dat", ".ener", ".tbl", ".data"}
ARRAYS = {".nc", ".nc4", ".netcdf", ".h5", ".hdf", ".hdf5", ".npy"}


def numeric(x):
    try:
        n = float(str(x).replace("D", "E").replace("d", "e"))
        return math.isfinite(n)
    except ValueError:
        return False


def sample(columns, rows, label, limited=False, total=None):
    columns = list(columns)
    width = min(len(columns), COLS)
    if not width:
        return None
    limited |= width < len(columns)
    names = [str(x)[:96] or f"Column {i + 1}" for i, x in enumerate(columns[:width])]
    if detect_secrets(" ".join(names)) or any(
        re.fullmatch(r"(?i)password|passwd|secret|token|api[_-]?key|private[_-]?key", x)
        for x in names
    ):
        return None
    out = []
    remaining = TEXT_BUDGET
    for row in rows:
        if len(out) >= min(ROWS, CELL_BUDGET // width) or remaining <= 0:
            limited = True
            break
        fields = []
        for x in row[:width]:
            if x is None:
                fields.append("")
                continue
            value = str(x)
            limited |= len(value) > 512
            fields.append(value[:512])
        remaining -= sum(map(len, fields))
        if detect_secrets(" ".join(fields)):
            fields = ["[REDACTED]"] * width
        out.append(fields + [""] * (width - len(fields)))
    if not out:
        return None
    return dict(columns=names, rows=out, label=label, limited=limited, total=total)


def text_table(path, text, limited=False, tail=False):
    ext = path.suffix.lower()
    if ext in {".jsonl", ".ndjson", ".json"}:
        objects = []
        if ext == ".json":
            if limited:
                return None
            obj = json.loads(text)
            if isinstance(obj, list):
                objects = obj[: ROWS + 1]
        else:
            lines = text.splitlines()
            limited |= len(lines) > ROWS
            for line in lines[-ROWS:] if tail else lines[:ROWS]:
                try:
                    objects.append(json.loads(line))
                except (ValueError, RecursionError):
                    limited = True
        if not objects or not all(isinstance(obj, dict) for obj in objects):
            return None
        keys = list(dict.fromkeys(k for row in objects for k in row))[: COLS + 1]
        return sample(keys, ([obj.get(k) for k in keys] for obj in objects), "Records", limited)
    if ext in {".csv", ".tsv", ".tab"}:
        sep = "\t" if ext != ".csv" else ","
        try:
            sep = csv.Sniffer().sniff(text[:4096], delimiters=",;\t|").delimiter
        except csv.Error:
            pass
        records = csv.reader(io.StringIO(text, newline=""), delimiter=sep)
        first = next(records, [])
        if not first:
            return None
        header = not any(numeric(x) for x in first)
        import itertools

        if tail:
            capacity = min(ROWS, CELL_BUDGET // min(len(first), COLS))
            recent = deque(
                records if header else itertools.chain([first], records), maxlen=capacity + 1
            )
            if len(recent) > capacity:
                limited = True
                recent.popleft()
            return sample(
                first if header else [f"Column {i + 1}" for i in range(len(first))],
                recent,
                "Delimited text · latest",
                limited,
            )
        return sample(
            first if header else [f"Column {i + 1}" for i in range(len(first))],
            records if header else itertools.chain([first], records),
            "Delimited text",
            limited,
        )
    if len(text) > MAX_TEXT or "\x00" in text:
        return None
    header = []
    legends = {}
    rows = []
    label = "Numeric table"
    thermo = False
    lines = text.splitlines()
    limited |= len(lines) > 12000
    for line in lines[-12000:]:
        line = line.strip()
        if not line or len(line) > 8192:
            continue
        if line.startswith("@"):
            m = re.match(r'@\s+s(\d{1,3})\s+legend\s+"([^"]+)"', line)
            if m:
                legends[int(m[1]) + 1] = m[2]
            continue
        if line.startswith("#"):
            if not rows:
                header = line[1:].split()
            continue
        vals = line.split()
        if (
            vals[0] == "Step"
            and len(vals) > 1
            and any(x in vals for x in ("Temp", "PotEng", "Press", "TotEng", "Time", "E_pair"))
        ):
            if vals != header:
                rows = []
            thermo = True
            header = vals
            label = "LAMMPS thermodynamics"
            continue
        if thermo and line.startswith("Loop time"):
            thermo = False
        if label.startswith("LAMMPS") and not thermo:
            continue
        if (
            len(vals) <= COLS
            and numeric(vals[0])
            and all(numeric(v) or v.lower() in {"nan", "na", "n/a", "-"} for v in vals[1:])
        ):
            rows.append(vals)
        elif not rows and len(vals) <= COLS and not thermo:
            header = vals
    if not rows:
        return None
    width, count = Counter(map(len, rows)).most_common(1)[0]
    if (
        ext not in DELIMITED
        and not label.startswith("LAMMPS")
        and (width < 2 or count < 2 or count * 2 < text.count("\n"))
    ):
        return None
    if ext == ".ener" and width == 7:
        header = [
            "Step",
            "Time (fs)",
            "Kinetic (a.u.)",
            "Temperature (K)",
            "Potential (a.u.)",
            "Conserved (a.u.)",
            "Wall (s)",
        ]
        label = "CP2K energy"
    if ext == ".xvg":
        label = "XVG"
        x = re.search(r'@\s+xaxis\s+label\s+"([^"]+)"', text)
        legends[0] = x[1] if x else "X"
    names = [
        legends.get(i, header[i] if len(header) == width else f"Column {i + 1}")
        for i in range(width)
    ]
    keep = min(ROWS, CELL_BUDGET // width)
    return sample(
        names,
        [r for r in rows if len(r) == width][-keep:],
        label,
        limited or count > keep or count != len(rows),
    )


def array_table(path, key=""):
    ext = path.suffix.lower()

    def take(arr):
        if not arr.shape or arr.dtype.kind not in "biuf" or arr.dtype.itemsize > 16:
            raise ValueError("Choose a nonempty numeric array.")
        shape = arr.shape
        idx = (0,) * max(0, len(shape) - 2)
        n = 1 if len(shape) == 1 else min(COLS, shape[-1])
        m = min(ROWS, CELL_BUDGET // max(1, n), shape[0 if len(shape) == 1 else -2])
        if not m or not n:
            raise ValueError("Empty array.")
        data = arr[:m] if len(shape) == 1 else arr[(*idx, slice(0, m), slice(0, n))]
        return sample(
            [f"[{i}]" for i in range(n)],
            data.reshape(m, n),
            f"{key or 'Array'} · {shape} · first plane",
            math.prod(shape) > m * n,
        )

    with _DATA_LOCK:
        if ext == ".npy":
            return take(import_module("numpy").load(path, mmap_mode="r", allow_pickle=False))
        if ext in {".nc", ".nc4", ".netcdf"}:
            with import_module("netCDF4").Dataset(str(path), "r") as f:
                return take(f.variables[key])
        h5 = import_module("h5py")
        with h5.File(path, "r") as f:
            node = f
            for part in key.split("/"):
                if not part or not isinstance(node.get(part, getlink=True), h5.HardLink):
                    raise ValueError("Only local datasets are supported.")
                node = node[part]
            if not isinstance(node, h5.Dataset) or node.is_virtual or node.external:
                raise ValueError("Select an internal numeric dataset.")
            return take(node)


def parquet(path):
    pq = import_module("pyarrow.parquet")
    with pq.ParquetFile(
        path, thrift_string_size_limit=8388608, thrift_container_size_limit=100000
    ) as f:
        names = f.schema_arrow.names
        if not names or not f.metadata.num_rows:
            return None
        batch = next(
            f.iter_batches(
                batch_size=min(ROWS, CELL_BUDGET // min(COLS, len(names))),
                columns=names[:COLS],
                use_threads=False,
            )
        )
        return sample(
            names,
            zip(*(col.to_pylist() for col in batch.columns)),
            "Parquet",
            batch.num_rows < f.metadata.num_rows,
            f.metadata.num_rows,
        )
