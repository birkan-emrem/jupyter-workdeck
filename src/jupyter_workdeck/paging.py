"""Byte-oriented navigation with bounded line lookup."""

from __future__ import annotations

from .security import detect_secrets
from .validation import bounded_int

PAGE = 48 * 1024
SCAN = 4 * 1024**2


def integer(body, key, default=0):
    return bounded_int(body, key, default=default, minimum=0, maximum=2**53 - 1)


def seek_line(path, body):
    line = max(1, integer(body, "line", 1))
    start = integer(body, "offset")
    need = max(0, line - integer(body, "current", 1))
    with path.open("rb") as f:
        f.seek(start)
        data = f.read(SCAN)
    count = data.count(b"\n")
    if need > count:
        if len(data) < SCAN:
            raise ValueError("Line is beyond the end of the file.")
        return dict(offset=start + len(data), current=line - need + count, more=True)
    pos = 0
    if need:
        lo, hi = 0, len(data)
        while lo < hi:
            mid = (lo + hi) // 2
            if data.count(b"\n", 0, mid) < need:
                lo = mid + 1
            else:
                hi = mid
        pos = lo
    return dict(offset=start + pos, current=line, more=False)


def page(path, body, hexadecimal=False):
    size = path.stat().st_size
    limit = 2048 if hexadecimal else PAGE
    offset = min(size, integer(body, "offset"))
    direction = body.get("direction")
    end = (
        size
        if direction == "tail"
        else offset
        if direction == "previous"
        else min(size, offset + limit)
    )
    start = max(0, end - limit) if direction in {"tail", "previous"} else offset
    with path.open("rb") as f:
        f.seek(max(0, start - 1))
        prev = f.read(1) if start else b""
        data = f.read(end - start)
        after = f.read(1)
        if not hexadecimal:
            if direction in {"tail", "previous"} and start and prev != b"\n":
                nl = data.find(b"\n")
                if 0 <= nl < len(data) - 1:
                    start += nl + 1
                    data = data[nl + 1 :]
                    prev = b"\n"
                else:
                    while data and data[0] & 192 == 128:
                        prev = data[:1]
                        data = data[1:]
                        start += 1
            if direction not in {"tail", "previous"} and after:
                nl = data.rfind(b"\n")
                if nl >= 0:
                    data = data[: nl + 1]
                else:
                    while after and after[0] & 192 == 128 and len(data) < limit + 3:
                        data += after
                        after = f.read(1)
        end = start + len(data)
        first = None
        if start <= SCAN:
            f.seek(0)
            first = 1 + f.read(start).count(b"\n")
    text = data.decode("utf8", "replace")
    redacted = bool(detect_secrets(text))
    if redacted:
        text = "".join(
            "[REDACTED]" + ("\n" if line.endswith("\n") else "") if detect_secrets(line) else line
            for line in text.splitlines(keepends=True)
        )
    if hexadecimal and redacted:
        raise ValueError("Possible credentials in this page. Hex view withheld.")
    return dict(
        start=start,
        end=end,
        size=size,
        first=first,
        partial=bool(start and prev != b"\n"),
        redacted=redacted,
        text="" if hexadecimal else text,
        bytes=list(data) if hexadecimal else [],
    )
