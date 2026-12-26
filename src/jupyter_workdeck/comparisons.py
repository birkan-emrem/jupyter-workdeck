"""Read-only comparisons and local Git inspection. Never run project commands."""

from __future__ import annotations

import difflib
import os
from importlib import import_module

from .security import authorize, detect_secrets, looks_binary

DIFF_LIMIT = 128 * 1024


def _lines(raw):
    return [
        "[REDACTED]" if detect_secrets(line) else line[:1000]
        for line in raw.decode("utf8", "replace").splitlines()[:1500]
    ]


def diff(a, b):
    if looks_binary(a) or looks_binary(b):
        return {
            "summary": "Binary content matches" if a == b else "Binary content differs",
            "rows": [],
        }
    left, right = _lines(a), _lines(b)
    rows = []
    for op, i, j, k, l in difflib.SequenceMatcher(None, left, right).get_opcodes():
        for offset in range(max(j - i, l - k)):
            rows.append(
                [
                    op,
                    i + offset + 1 if i + offset < j else "",
                    left[i + offset] if i + offset < j else "",
                    k + offset + 1 if k + offset < l else "",
                    right[k + offset] if k + offset < l else "",
                ]
            )
    return {
        "rows": rows,
        "summary": "Same contents" if a == b else "Different contents",
        "limited": max(len(a), len(b)) >= DIFF_LIMIT
        or max(a.count(b"\n"), b.count(b"\n")) >= 1500
        or any(len(s) >= 1000 for s in left + right),
    }


def _entries(path, ctx):
    result = {}
    with os.scandir(path) as entries:
        for i, item in enumerate(entries):
            if i >= 1000:
                return result, True
            if item.name.startswith(".") or item.is_symlink():
                continue
            try:
                p = authorize(item.path, "preview", ctx)
                if p.is_file():
                    result[item.name] = p.stat().st_size
                elif p.is_dir():
                    result[item.name] = "Folder"
            except (OSError, ValueError):
                continue
    return result, False


def compare(path, other, ctx):
    if path.is_file() and other.is_file():
        with path.open("rb") as a, other.open("rb") as b:
            result = diff(a.read(DIFF_LIMIT), b.read(DIFF_LIMIT))
        if max(path.stat().st_size, other.stat().st_size) > DIFF_LIMIT:
            result.update(limited=True, summary="First 128 KiB · " + result["summary"])
        return result
    if not (path.is_dir() and other.is_dir()):
        raise ValueError("Choose two files or two folders.")
    a, la = _entries(path, ctx)
    b, lb = _entries(other, ctx)
    rows = []
    budget = 8 * 1024**2
    for name in sorted(a.keys() | b.keys()):
        if name not in a:
            status = "Right only"
        elif name not in b:
            status = "Left only"
        elif a[name] != b[name]:
            status = "Different"
        elif a[name] == "Folder":
            status = "Both folders"
        elif a[name] <= min(1024**2, budget):
            budget -= a[name]
            with (path / name).open("rb") as x, (other / name).open("rb") as y:
                status = "Equal" if x.read(a[name] + 1) == y.read(a[name] + 1) else "Different"
        else:
            status = "Same size · unchecked"
        rows.append([name, a.get(name, "—"), b.get(name, "—"), status])
    return {
        "folders": True,
        "rows": rows,
        "limited": la or lb,
        "summary": "Current level · visible entries only",
    }


def git_view(path, ctx):
    root = path if path.is_dir() else path.parent
    while not (root / ".git").exists() and root != ctx.safe_root:
        if root.parent == root:
            raise ValueError("No repository inside this workspace.")
        root = authorize(root.parent, "preview", ctx)
    git = root / ".git"
    if not git.is_dir() or git.is_symlink():
        raise ValueError("Open a regular Git checkout within the workspace.")
    for name in (
        "HEAD",
        "objects",
        "refs",
        "config",
        "index",
        "packed-refs",
        "commondir",
        "objects/info/alternates",
    ):
        item = git / name
        if item.is_symlink() or (
            name in {"commondir", "objects/info/alternates"} and item.exists()
        ):
            raise ValueError("Linked repositories and alternate object stores are unsupported.")
    Repo = import_module("dulwich.repo").Repo
    result: dict = {"history": [], "changes": [], "branches": []}
    with Repo(str(root)) as repo:
        ref = repo.refs.read_ref(b"HEAD") or b""
        result["branch"] = ref.decode("utf8", "replace").removeprefix("ref: refs/heads/")
        result["branches"] = sorted(
            k.decode("utf8", "replace") for k in repo.refs.keys(b"refs/heads")
        )[:50]
        try:
            head = repo[repo.head()]
        except KeyError:
            head = None
        commit = head
        while commit and len(result["history"]) < 12:
            subject = (commit.message.decode("utf8", "replace").splitlines() or [""])[0][:200]
            result["history"].append(
                [commit.id.decode()[:10], "[REDACTED]" if detect_secrets(subject) else subject]
            )
            commit = repo[commit.parents[0]] if commit.parents else None
        index = repo.open_index()
        tree = repo[head.tree] if head else None

        def at_head(key):
            if tree:
                try:
                    return tree.lookup_path(repo.__getitem__, key)[1]
                except KeyError:
                    pass
            return None

        def status(key, p):
            old = at_head(key)
            if key not in index:
                return "Staged deletion" if old else "Untracked"
            entry = index[key]
            if not hasattr(entry, "sha"):
                return "Conflict"
            state = [] if entry.sha == old else ["Staged"]
            if not p.exists():
                state.append("Missing")
            elif p.is_file():
                if p.stat().st_size <= DIFF_LIMIT:
                    with p.open("rb") as stream:
                        if (
                            import_module("dulwich.objects")
                            .Blob.from_string(stream.read(DIFF_LIMIT + 1))
                            .id
                            != entry.sha
                        ):
                            state.append("Modified")
                else:
                    state.append("Large · unchecked")
            return ", ".join(state) or "Clean"

        if path.is_file():
            key = os.fsencode(path.relative_to(root).as_posix())
            result["status"] = status(key, path)
            sha = at_head(key)
            if sha and path.stat().st_size <= DIFF_LIMIT:
                obj = repo[sha]
                if getattr(obj, "type_name", None) == b"blob" and obj.raw_length() <= DIFF_LIMIT:
                    with path.open("rb") as f:
                        result["diff"] = diff(obj.data, f.read(DIFF_LIMIT))
        else:
            for n, key in enumerate(index):
                if n >= 300:
                    result["limited"] = True
                    break
                try:
                    p = authorize(root / os.fsdecode(key), "preview", ctx)
                    if path not in p.parents:
                        continue
                    label = status(key, p)
                    if label != "Clean":
                        result["changes"].append([p.relative_to(path).as_posix(), label])
                except (OSError, ValueError):
                    continue
    return result
