"""Authenticated preview dispatcher shared by the local and hosted workspace."""

from __future__ import annotations

import base64
import csv
import math
import re
from pathlib import Path

from . import calculation_logs, comparisons, datasets, documents, paging, trajectories, volumes
from .preview import preview_file
from .science import MAX_TEXT, electronic
from .security import authorize, looks_binary
from .validation import bounded_text


def _window(path, tail):
    size = path.stat().st_size
    with path.open("rb") as f:
        start = max(0, size - MAX_TEXT) if tail else 0
        f.seek(start)
        raw = f.read(MAX_TEXT)
    if start:
        raw = raw.partition(b"\n")[2]
    elif len(raw) < size:
        raw = raw.rpartition(b"\n")[0]
    return raw.decode("utf-8-sig", "replace"), size > MAX_TEXT


def _signals(path, head):
    if re.search(
        r"\b(?:TOTEN|total energy|estimated scf accuracy|Total force|energy without entropy|FINAL SINGLE POINT ENERGY|SCF Done|Potential Energy|(?:train(?:ing)?|val(?:idation)?)[_ ]loss|loss|acc(?:uracy)?|residual)\b|ENERGY\||(?:DAV|RMM|CG):| F=|#SBATCH",
        head,
        re.I,
    ):
        return electronic(path)
    return {}


def _spectra(path, text, limited):
    kind = path.name.upper().split(".")[0]
    lines = text.splitlines()
    if kind == "DOSCAR":
        n = int(lines[5].split()[2])
        rows = [line.split() for line in lines[6 : 6 + min(n, datasets.ROWS)]]
        labels = (
            ["Energy (eV)", "DOS", "Integrated DOS"]
            if len(rows[0]) == 3
            else ["Energy (eV)", "Up", "Down", "Integrated up", "Integrated down"]
        )
        return datasets.sample(labels, rows, "VASP · total DOS", limited or n > len(rows))
    if kind == "EIGENVAL":
        _, points, bands = map(int, lines[5].split()[:3])
        if not (0 < points < 1000000 and 0 < bands < 1000000):
            return None
        it = iter(line.split() for line in lines[6:] if line.strip())
        rows = []
        for k in range(points):
            if not next(it, None):
                break
            for _ in range(bands):
                record = next(it, None)
                if not record:
                    break
                rows.append([k + 1, *record])
                if len(rows) >= datasets.ROWS:
                    break
            if len(rows) >= datasets.ROWS:
                break
        labels = (
            ["k point", "Band", "Energy (eV)", "Occupation"]
            if len(rows[0]) == 4
            else ["k point", "Band", "Up (eV)", "Down (eV)", "Occupation up", "Occupation down"]
        )
        return datasets.sample(
            labels, rows, "VASP · eigenvalues", limited or points * bands > len(rows)
        )
    return None


def _enrich(p, ctx, body, v):
    ext = p.suffix.lower()
    size = v["size"]
    if ext in documents.OFFICE:
        v.update(documents.office(p, paging.integer(body, "sheet")))
        return None
    if ext in documents.MEDIA:
        if size <= 12 * 1024**2:
            with p.open("rb") as f:
                v["media"] = {
                    "mime": documents.MEDIA[ext],
                    "content": base64.b64encode(f.read(12 * 1024**2)).decode(),
                }
        else:
            v["notice"] = "Media preview is limited to 12 MiB. Download to play the full file."
        return None
    if ext in {".parquet", ".pq"}:
        v["table"] = datasets.parquet(p)
        return None
    if volumes.supported(p):
        v["volume"] = volumes.grid(p)
        return None
    if ext in trajectories.BINARY:
        v["trajectory"] = True
        name = bounded_text(body, "topology", max_length=4096)
        top = authorize(p.parent / Path(name), "preview", ctx) if name else None
        if top and (not top.is_file() or top.suffix.lower() not in {".gro", ".pdb", ".ent"}):
            raise ValueError("Choose a PDB or GRO file inside the workspace.")
        return trajectories.binary_frames(p, top)
    if ext in trajectories.TEXT:
        return trajectories.text_frames(p)
    if p.name.lower() == "xdatcar":
        return trajectories.xdat_tail(p)
    if ext in datasets.ARRAYS:
        if ext == ".npy" or body.get("dataset"):
            v["table"] = datasets.array_table(p, bounded_text(body, "dataset", max_length=2048))
        return None
    if (
        v["binary"]
        or ext in {".pdb", ".ent", ".cif", ".vasp", ".pdf", ".svg"}
        or p.name.lower() in {"poscar", "contcar"}
    ):
        return None
    if p.name.lower() == "vasprun.xml":
        text, limited = _window(p, True)
        result = calculation_logs.vasprun(text, limited)
        if result:
            return result
    if ext in documents.STRUCTURED:
        if size <= 1500000:
            text, _ = _window(p, False)
            v.update(documents.structured(ext, text))
        if ext != ".json":
            return None
    spectra = p.name.upper().split(".")[0] in {"DOSCAR", "EIGENVAL"}
    text, limited = _window(
        p,
        not spectra and (ext not in {".csv", ".tsv", ".tab", ".json"} or body.get("tail") is True),
    )
    if spectra:
        v["table"] = _spectra(p, text, limited)
        return None
    if ext in datasets.DELIMITED or ext in {".json", ".jsonl", ".ndjson"}:
        tail = body.get("tail") is True
        if limited and tail and ext in {".csv", ".tsv", ".tab"}:
            with p.open("rb") as f:
                first = f.readline(65536).decode("utf-8-sig", "replace")
            if first.endswith("\n") and not any(
                datasets.numeric(x) for x in re.split("[,;\\t|]", first)
            ):
                text = first + text
        v["table"] = datasets.text_table(p, text, limited, tail)
        if v.get("table"):
            return None
    plot = calculation_logs.gromacs(text, limited) if "Energies (kJ/mol)" in text else {}
    plot = plot or _signals(p, text)
    if "TOTAL-FORCE" in text or "ATOMIC_POSITIONS" in text:
        with p.open("rb") as f:
            head = f.read(256 * 1024).decode("utf8", "replace")
        try:
            atoms = trajectories.output_frames(text, head, limited)
            if atoms:
                if plot:
                    v["positions"] = atoms
                else:
                    return atoms
        except (ValueError, IndexError):
            v["notice"] = "Position block incomplete or unsupported."
    if not plot and ext not in {".py", ".sh", ".js", ".html", ".md", ".css", ".xml"}:
        v["table"] = datasets.text_table(p, text, limited)
    return plot


def inspect_file(path, ctx, body):
    p = authorize(path, "preview", ctx)
    mode = bounded_text(body, "inspector", max_length=24)
    if mode == "compare":
        other = authorize(
            bounded_text(body, "other", max_length=4096, allow_empty=False), "preview", ctx
        )
        return comparisons.compare(p, other, ctx)
    if mode == "git":
        try:
            return comparisons.git_view(p, ctx)
        except ImportError as exc:
            raise ValueError("Install jupyter-workdeck[git] in the server environment.") from exc
    if not p.is_file():
        raise ValueError("Select a regular file.")
    if mode in {"raw", "hex"}:
        return paging.page(p, body, mode == "hex")
    if mode == "line":
        return paging.seek_line(p, body)
    if mode == "surface" and volumes.supported(p):
        level = float(body.get("level", ""))
        if not math.isfinite(level):
            raise ValueError("Enter a finite level.")
        try:
            return volumes.grid(p, level)
        except ImportError as exc:
            raise ValueError("Install jupyter-workdeck[volumes] for isosurfaces.") from exc
    if mode != "open":
        raise ValueError("Unknown preview mode.")
    stat = p.stat()
    ext = p.suffix.lower()
    with p.open("rb") as f:
        header = f.read(4096)
    v = {
        "size": stat.st_size,
        "binary": looks_binary(header)
        or ext
        in trajectories.BINARY
        | documents.OFFICE
        | datasets.ARRAYS
        | set(documents.MEDIA)
        | {".parquet", ".pq", ".pdf", ".zip", ".gz"},
        "stamp": f"{stat.st_ino}:{stat.st_size}:{stat.st_mtime_ns}",
    }
    result = None
    try:
        extra = _enrich(p, ctx, body, v)
        if extra:
            result = {"kind": "science", **extra}
    except ImportError as exc:
        group = (
            "office"
            if ext in documents.OFFICE
            else "structured"
            if ext in documents.STRUCTURED
            else "trajectories"
            if ext in trajectories.BINARY
            else "volumes"
            if volumes.supported(p)
            else "data"
        )
        v["notice"] = (
            f"Server import failed for {exc.name}. Check jupyter-workdeck[{group}] and open a fresh server session."
        )
    except (
        ValueError,
        IndexError,
        KeyError,
        TypeError,
        RuntimeError,
        OverflowError,
        OSError,
        RecursionError,
        csv.Error,
    ) as exc:
        v["notice"] = "Reader unavailable · " + str(exc)[:180]
    except Exception:
        v["notice"] = "Unsupported or incomplete data. Use the raw viewer."
    if not result and v.get("table") and ext not in datasets.ARRAYS:
        result = {"kind": "metadata", "message": v["table"]["label"]}
    if not result and not (
        v.get("media") or v.get("volume") or v.get("document") or ext in documents.OFFICE
    ):
        try:
            result = preview_file(p, ctx)
        except Exception:
            v["notice"] = "Preview failed. Use the raw viewer."
    if not result:
        result = {"kind": "metadata", "message": v.get("notice", "Select a view above.")}
    if ext in datasets.ARRAYS - {".npy"} and result.get("view") == "table":
        v["datasets"] = [r[0] for r in result["rows"] if r[1] != "Group"]
    if result.get("traces") and not v.get("table"):
        traces = result["traces"]
        n = max(len(t["series"]) for t in traces)
        v["table"] = datasets.sample(
            ["Occurrence", *[t["label"] + " " + t["unit"] for t in traces]],
            (
                [i + 1, *[t["series"][i] if len(t["series"]) > i else None for t in traces]]
                for i in range(n)
            ),
            "Independent series · occurrence within window",
            any(t["limited"] for t in traces),
        )
    return {"name": p.name, "size": stat.st_size, **result, "viewer": v}
