"""Small, user-scoped Slurm adapter. No scheduler commands run at import."""

from __future__ import annotations

import hashlib
import os
import re
import secrets
import shutil
import socket
import subprocess
import threading
import time
from pathlib import Path
from typing import Any

from .security import SecurityContext, WorkdeckSecurityError, authorize

QUEUE = ["squeue", "--me", "--noheader", "--array", "--format=%i|%T|%P|%C|%D|%b|%M|%L|%R|%j"]
_FIELDS = (
    "id",
    "state",
    "partition",
    "cpus",
    "nodes",
    "gres",
    "elapsed",
    "remaining",
    "reason",
    "name",
)
_CONFIRM: dict[str, tuple[float, str, str, str]] = {}
_LOCK = threading.Lock()
_JOB_ID = re.compile(r"[0-9]+(?:_[0-9]+)?")


def _run(args: list[str], *, cwd: Path | None = None, script: bytes | None = None) -> str:
    executable = shutil.which(args[0])
    if not executable:
        raise RuntimeError(f"{args[0]} is unavailable on the Jupyter host.")
    try:
        proc = subprocess.run(
            [executable, *args[1:]],
            cwd=cwd,
            input=script,
            capture_output=True,
            timeout=12,
            check=False,
        )
    except subprocess.TimeoutExpired as e:
        raise RuntimeError(f"{args[0]} timed out. Check the queue before retrying.") from e
    if proc.returncode:
        raise RuntimeError(
            proc.stderr.decode("utf8", "replace").strip()[:1000] or f"{args[0]} failed."
        )
    return proc.stdout.decode("utf8", "replace")


def queue() -> list[dict[str, str]]:
    rows = []
    for line in _run(QUEUE).splitlines():
        fields = [x.strip() for x in line.split("|", 9)]
        if len(fields) == len(_FIELDS):
            rows.append(dict(zip(_FIELDS, fields)))
    return rows


def history() -> dict[str, Any]:
    """One explicit, allocation-only accounting query for the server user."""
    if not shutil.which("sacct"):
        raise RuntimeError("sacct is unavailable on the Jupyter host.")
    if not hasattr(os, "getuid"):
        raise RuntimeError("Slurm accounting requires a POSIX host.")
    fields = ("id", "state", "partition", "cpus", "nodes", "elapsed", "end", "exit", "name")
    raw = _run(
        [
            "sacct",
            "--noheader",
            "--parsable2",
            "--allocations",
            "--user=" + str(os.getuid()),
            "--starttime=now-24hours",
            "--endtime=now",
            "--format=JobID,State,Partition,AllocCPUS,NNodes,Elapsed,End,ExitCode,JobName",
        ]
    )
    jobs = []
    for line in raw.splitlines():
        row = [v.strip() for v in line.split("|", len(fields) - 1)]
        if len(row) != len(fields) or row[6] in ("", "Unknown", "None", "N/A"):
            continue
        if row[1].split(" ", 1)[0].rstrip("+") in (
            "PENDING",
            "RUNNING",
            "CONFIGURING",
            "SUSPENDED",
            "COMPLETING",
            "RESIZING",
        ):
            continue
        jobs.append(dict(zip(fields, row)))
    jobs.sort(key=lambda r: r["end"], reverse=True)
    return {"ok": True, "jobs": jobs[:500], "truncated": len(jobs) > 500, "timestamp": time.time()}


def status() -> dict[str, Any]:
    available = bool(shutil.which("squeue"))
    allocation = {
        k: os.getenv("SLURM_" + k, "")
        for k in (
            "JOB_ID",
            "JOB_NAME",
            "JOB_CPUS_PER_NODE",
            "JOB_GPUS",
            "JOB_NUM_NODES",
            "CPUS_PER_TASK",
            "MEM_PER_NODE",
            "JOB_END_TIME",
            "JOB_START_TIME",
            "JOB_PARTITION",
            "NTASKS",
            "MEM_PER_CPU",
        )
    }
    resources = {}
    try:
        import psutil

        resources = {
            "host_cpu": psutil.cpu_percent(interval=0.1),
            "host_ram": psutil.virtual_memory().percent,
        }
    except (ImportError, OSError):
        pass
    issue = ""
    jobs = []
    if available:
        try:
            jobs = queue()
        except (RuntimeError, OSError) as exc:
            issue = str(exc)
    return {
        "ok": True,
        "queue_error": issue,
        "accounting": bool(shutil.which("sacct")),
        "host": socket.gethostname(),
        "available": available,
        "resources": resources,
        "allocation": allocation,
        "jobs": jobs[:2500],
        "truncated": len(jobs) > 2500,
        "timestamp": time.time(),
    }


def _file(ctx: SecurityContext, name: str) -> Path:
    raw = Path(name)
    p = authorize(raw if raw.is_absolute() else ctx.safe_root / raw, "read", ctx)
    if not p.is_file():
        raise ValueError("Select an existing file in this workspace.")
    return p


def tail(ctx: SecurityContext, name: str) -> dict:
    path = _file(ctx, name)
    with path.open("rb") as stream:
        st = os.fstat(stream.fileno())
        stream.seek(max(0, st.st_size - 65536))
        data = stream.read(65536)
    if b"\x00" in data:
        raise ValueError("Select a text output file.")
    lines = data.decode("utf8", "replace").splitlines()
    if st.st_size > 65536 and lines:
        lines = lines[1:]
    return {
        "ok": True,
        "text": "\n".join(lines[-120:]),
        "size": st.st_size,
        "modified": st.st_mtime,
        "limited": st.st_size > 65536 or len(lines) > 120,
    }


def _intent(ctx: SecurityContext, action: str, target: str) -> tuple[str, bytes | None, str]:
    if action == "cancel":
        if not _JOB_ID.fullmatch(target):
            raise ValueError("Select one job or one array task.")
        row = next((r for r in queue() if r["id"] == target), None)
        if not row:
            raise PermissionError("This job is no longer in your active queue.")
        return "Cancel job " + target + " · " + row["name"], None, row["name"]
    if action != "submit":
        raise ValueError("Unknown scheduler operation.")
    path = _file(ctx, target)
    if path.suffix.lower() not in {".sbatch", ".slurm", ".sh"}:
        raise ValueError("Choose a .sbatch, .slurm or .sh script.")
    with path.open("rb") as stream:
        script = stream.read(262145)
    if len(script) > 262144 or not script.startswith(b"#!") or b"\0" in script:
        raise ValueError("A batch script needs a shebang and must fit within 256 KiB.")
    script.decode("utf-8")
    return f"Submit {path.name} from {ctx.safe_root}", script, hashlib.sha256(script).hexdigest()


def dispatch(action: str, body: dict, ctx: SecurityContext) -> dict:
    if action == "jobs_status":
        return status()
    if action == "jobs_history":
        return history()
    if action == "jobs_tail":
        return tail(ctx, str(body.get("file", "")))
    if action == "jobs_gpu":
        if shutil.which("nvidia-smi"):
            output = _run(
                [
                    "nvidia-smi",
                    "--query-gpu=index,name,utilization.gpu,memory.used,memory.total",
                    "--format=csv",
                ]
            )
        elif shutil.which("xpu-smi"):
            index = str(body.get("device", "0"))
            if not index.isdigit() or len(index) > 3:
                raise ValueError("Invalid GPU index.")
            output = _run(["xpu-smi", "stats", "-d", index])
        else:
            raise RuntimeError("No supported GPU tool found on this host.")
        return {"ok": True, "text": output[:8000]}
    if action not in ("jobs_prepare", "jobs_confirm") or "jobs.control" not in ctx.scopes:
        raise WorkdeckSecurityError("Job control requires explicit opt-in.")
    op, target = str(body.get("operation", "")), str(body.get("target", "")).strip()
    saved = None
    if action == "jobs_confirm":
        with _LOCK:
            saved = _CONFIRM.pop(str(body.get("ticket", "")), None)
        if not saved or saved[0] <= time.monotonic() or saved[1:3] != (ctx.session_id, op):
            raise PermissionError("Confirmation expired or the selection changed. Review again.")
    label, script, digest = _intent(ctx, op, target)
    key = hashlib.sha256((target + "\0" + digest).encode()).hexdigest()
    now = time.monotonic()
    with _LOCK:
        for ticket in list(_CONFIRM):
            if _CONFIRM[ticket][0] <= now:
                _CONFIRM.pop(ticket)
        if action == "jobs_prepare":
            if len(_CONFIRM) >= 128:
                raise RuntimeError("Too many pending confirmations. Retry in a minute.")
            ticket = secrets.token_urlsafe(24)
            _CONFIRM[ticket] = (now + 60, ctx.session_id, op, key)
            return {
                "ok": True,
                "ticket": ticket,
                "label": label,
                "script": script.decode() if script else "",
            }
        if not saved or saved[0] <= now or saved[3] != key:
            raise PermissionError("Confirmation expired or the selection changed. Review again.")
    if script is not None:
        message = _run(["sbatch", "--parsable"], cwd=ctx.safe_root, script=script)
        return {"ok": True, "message": "Submitted job " + message.strip()[:160]}
    _run(["scancel", target])
    return {"ok": True, "message": "Cancellation requested for " + target}
