"""Offline, read-only views. No macros, active markup or network references."""

from __future__ import annotations

import json
import re
from importlib import import_module
from itertools import islice
from zipfile import ZipFile

from .datasets import COLS, ROWS, sample
from .security import detect_secrets

OFFICE = {".xlsx", ".xlsm", ".xls", ".docx", ".pptx", ".odt", ".odp", ".ods"}
STRUCTURED = {".json", ".yaml", ".yml", ".xml", ".geojson", ".ipynb"}
MEDIA = {
    ".mp4": "video/mp4",
    ".webm": "video/webm",
    ".ogv": "video/ogg",
    ".mp3": "audio/mpeg",
    ".wav": "audio/wav",
    ".ogg": "audio/ogg",
    ".flac": "audio/flac",
    ".m4a": "audio/mp4",
}
MAX_BYTES = 16 * 1024 * 1024


def _xml(data):
    return import_module("defusedxml.ElementTree").fromstring(data, forbid_dtd=True)


def _local(tag):
    return tag.split("}")[-1]


def _office_xml(z, name):
    if z.getinfo(name).file_size > MAX_BYTES:
        raise ValueError("Document part exceeds 16 MiB.")
    return _xml(z.read(name))


def office(path, index=0):
    if path.stat().st_size > MAX_BYTES * 2:
        raise ValueError("Office preview limit is 32 MiB.")
    ext = path.suffix.lower()

    def sheet(names, rows, total):
        first = next(rows, [])
        labels = [v if v is not None else "" for v in first]
        data = sample(labels, rows, names[index], total > ROWS + 1, total=max(0, total - 1))
        if not data:
            data = sample([f"Column {i + 1}" for i in range(len(first))], [first], names[index])
        return {
            "sheets": names,
            "sheet": index,
            "table": data,
            "document": "" if data else "Empty sheet",
        }

    if ext == ".xls":
        book = import_module("xlrd").open_workbook(str(path), on_demand=True)
        try:
            ws = book.sheet_by_index(index)
            return sheet(
                book.sheet_names(),
                (ws.row_values(i, 0, COLS + 1) for i in range(ws.nrows)),
                ws.nrows,
            )
        finally:
            book.release_resources()
    with ZipFile(path) as z:
        if len(z.filelist) > 2500 or sum(i.file_size for i in z.filelist) > 64 * 1024**2:
            raise ValueError("Expanded Office preview exceeds limits.")
        if ext in {".xlsx", ".xlsm"}:
            book = import_module("openpyxl").load_workbook(
                path, read_only=True, data_only=True, keep_links=False
            )
            try:
                ws = book.worksheets[index]
                names = [s.title for s in book.worksheets]
                return sheet(
                    names,
                    iter(
                        ws.iter_rows(
                            values_only=True,
                            max_row=min(ROWS + 2, ws.max_row or ROWS + 2),
                            max_col=min(COLS + 1, ws.max_column or COLS),
                        )
                    ),
                    ws.max_row or 0,
                )
            finally:
                book.close()
        if ext == ".ods":
            tables = _office_xml(z, "content.xml").findall(".//{*}table")
            names = [
                next((v for k, v in t.attrib.items() if _local(k) == "name"), str(i + 1))
                for i, t in enumerate(tables)
            ]
            records = tables[index].findall(".//{*}table-row")

            def odsrows():
                for row in records:
                    vals = []
                    for c in row:
                        repeats = next(
                            (
                                int(v)
                                for k, v in c.attrib.items()
                                if _local(k) == "number-columns-repeated"
                            ),
                            1,
                        )
                        vals.extend(["".join(c.itertext())[:512]] * min(COLS + 1, repeats))
                        if len(vals) > COLS:
                            break
                    yield vals

            return sheet(names, odsrows(), len(records))
        names = ["word/document.xml"] if ext == ".docx" else ["content.xml"]
        if ext == ".pptx":
            names = sorted(
                [k for k in z.namelist() if re.fullmatch(r"ppt/slides/slide\d+\.xml", k)],
                key=lambda k: int(re.findall(r"\d+", k)[0]),
            )
        blocks = []
        count = 0
        for num, name in enumerate(names[:100], 1):
            if ext == ".pptx":
                blocks.append(f"Slide {num}")
            for paragraph in _office_xml(z, name).iter():
                if _local(paragraph.tag) not in {"p", "h"}:
                    continue
                text = "".join(paragraph.itertext()).strip()
                if text:
                    blocks.append("[REDACTED]" if detect_secrets(text) else text)
                    count += len(text)
                if count > 300000 or len(blocks) > 4000:
                    return {"document": "\n\n".join(blocks)[:300000] + "\n\n[Partial preview]"}
        return {"document": "\n\n".join(blocks) or "No text found."}


def structured(ext, text):
    if len(text) > 1500000:
        raise ValueError("Tree preview is limited to 1.5 million characters.")
    if ext == ".xml":

        def convert(node, depth=0):
            if depth > 40:
                return "…"
            return {
                "tag": node.tag,
                "attributes": dict(node.attrib),
                "text": (node.text or "").strip(),
                "children": [convert(c, depth + 1) for c in islice(node, 500)],
            }

        value = convert(_xml(text))
    elif ext in {".yaml", ".yml"}:
        value = import_module("yaml").safe_load(text)
    else:
        value = json.loads(text)
    # Bound aliases, recursion and serialised node count independently of input size.
    budget = [12000, 1500000]
    seen = set()

    def visit(obj, level=0):
        budget[0] -= 1
        if level > 40 or budget[0] < 0 or budget[1] < 0:
            raise ValueError("Tree too complex. Use Raw.")
        if isinstance(obj, (dict, list)):
            if id(obj) in seen:
                return "[Repeated reference]"
            seen.add(id(obj))
            if isinstance(obj, list):
                return [visit(v, level + 1) for v in obj]
            return {
                str(k): "[REDACTED]" if detect_secrets(str(k) + "=value") else visit(v, level + 1)
                for k, v in obj.items()
            }
        if obj is None or isinstance(obj, (bool, int)):
            return obj
        if isinstance(obj, float) and abs(obj) < float("inf"):
            return obj
        s = str(obj)
        budget[1] -= len(s)
        return "[REDACTED]" if detect_secrets(s) else s

    obj = visit(value)
    result = {"tree": obj}
    if isinstance(obj, dict) and obj.get("type") in (
        "FeatureCollection",
        "Feature",
        "Point",
        "LineString",
        "Polygon",
        "MultiPolygon",
        "MultiLineString",
        "MultiPoint",
        "GeometryCollection",
    ):
        result["geo"] = True
        if obj.get("type") == "FeatureCollection" and isinstance(obj.get("features"), list):
            props = [
                f["properties"]
                for f in obj["features"]
                if isinstance(f, dict) and isinstance(f.get("properties"), dict)
            ]
            keys = list(dict.fromkeys(k for p in props for k in p))[:COLS]
            result["table"] = sample(
                keys, ([p.get(k) for k in keys] for p in props), "Feature properties"
            )
    return result
