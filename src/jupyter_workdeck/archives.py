"""Read bounded archive indexes without creating files or resolving member links."""

from __future__ import annotations

import gzip
import io
import stat
import struct
import tarfile
import zipfile
import zlib
from pathlib import Path, PurePosixPath

from .security import is_sensitive_path

MAX_ARCHIVE = 32 * 1024**2
MAX_DIRECTORY = 2 * 1024**2
MAX_ENTRIES = 2000


def _zip(data):
    # Check the directory budget before ZipFile constructs objects for every entry.
    index = data.rfind(b"PK\x05\x06", max(0, len(data) - 65557))
    if index < 0 or index + 22 > len(data):
        raise ValueError("Incomplete ZIP directory.")
    disk, first, local, total, size, offset, length = struct.unpack_from("<4H2LH", data, index + 4)
    if disk or first or local != total or index + 22 + length != len(data):
        raise ValueError("Split or incomplete ZIP files cannot be previewed.")
    if (
        size > MAX_DIRECTORY
        or total > 20000
        or offset + size != index
        or b"PK\x06\x07" in data[max(0, index - 20) : index]
    ):
        raise ValueError("Large, embedded and ZIP64 directories are outside the preview limits.")
    with zipfile.ZipFile(io.BytesIO(data), "r") as bundle:
        for info in bundle.infolist():
            kind = (
                "Folder"
                if info.is_dir()
                else "Link"
                if stat.S_ISLNK(info.external_attr >> 16)
                else "File"
            )
            if info.flag_bits & 1:
                kind = "Encrypted"
            yield info.filename, kind, info.file_size


def _tar(data, compressed):
    if compressed:
        with gzip.GzipFile(fileobj=io.BytesIO(data)) as stream:
            data = stream.read(MAX_ARCHIVE + 1)
        if len(data) > MAX_ARCHIVE:
            raise ValueError("Expanded TAR exceeds 32 MiB.")
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:") as bundle:
        for info in bundle:
            kind = (
                "Folder"
                if info.isdir()
                else "File"
                if info.isfile()
                else "Link"
                if info.issym() or info.islnk()
                else "Special"
            )
            yield info.name, kind, info.size


def archive_preview(path: Path) -> dict | None:
    name = path.name.lower()
    if not name.endswith((".zip", ".tar", ".tgz", ".tar.gz")):
        return None
    label = "ZIP" if name.endswith(".zip") else "TAR"
    size = path.stat().st_size
    base = {"kind": "science", "name": path.name, "size": size, "label": label + " contents"}
    try:
        if size > MAX_ARCHIVE:
            raise ValueError("Archive exceeds the 32 MiB preview limit.")
        with path.open("rb") as stream:
            data = stream.read(MAX_ARCHIVE + 1)
        if len(data) > MAX_ARCHIVE:
            raise ValueError("Archive exceeds the 32 MiB preview limit.")
        members = _zip(data) if label == "ZIP" else _tar(data, not name.endswith(".tar"))
        entries = []
        hidden = 0
        limited = False
        for i, (member, kind, bytes_) in enumerate(members):
            if i >= MAX_ENTRIES:
                limited = True
                break
            key = PurePosixPath(member.replace("\\", "/"))
            if (
                not key.parts
                or key.is_absolute()
                or any(v.startswith(".") for v in key.parts)
                or is_sensitive_path(Path(str(key)))
            ):
                hidden += 1
                continue
            entries.append([str(key)[:512], kind, bytes_])
        return {**base, "view": "archive", "entries": entries, "hidden": hidden, "limited": limited}
    except (
        OSError,
        ValueError,
        EOFError,
        tarfile.TarError,
        zipfile.BadZipFile,
        zlib.error,
        RecursionError,
    ) as exc:
        return {**base, "view": "notice", "message": "Archive index unavailable. " + str(exc)[:180]}
