"""Small, opt-in launcher suggestions. Never execute discovered desktop entries."""

from __future__ import annotations

import configparser
import json
import os
import re
import shlex
import shutil
import subprocess
import time
from functools import lru_cache
from itertools import islice
from pathlib import Path

from .apps_catalog import conda_executable
from .gui_runtime import module_environment, validate_module_names

GUI = {
    "code": "Visual Studio Code",
    "codium": "VSCodium",
    "kate": "Kate",
    "gedit": "Text Editor",
    "mousepad": "Mousepad",
    "geany": "Geany",
    "xterm": "XTerm",
    "firefox": "Firefox",
    "libreoffice": "LibreOffice",
    "soffice": "LibreOffice",
    "evince": "Document Viewer",
    "okular": "Okular",
    "gimp": "GIMP",
    "inkscape": "Inkscape",
    "vlc": "VLC",
    "spyder": "Spyder",
    "rstudio": "RStudio",
    "paraview": "ParaView",
    "pymol": "PyMOL",
    "VESTA": "VESTA",
    "vesta": "VESTA",
    "vmd": "VMD",
    "ovito": "OVITO",
    "xmgrace": "Grace",
    "blender": "Blender",
    "qgis": "QGIS",
    "krita": "Krita",
    "eog": "Image Viewer",
    "xclock": "Clock",
    "xeyes": "XEyes",
    "xcalc": "Calculator",
}
NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.+-]{0,127}")


def _directories(value):
    return [Path(p) for p in value.split(os.pathsep) if os.path.isabs(p)][:48]


def _entries(path, count):
    try:
        with os.scandir(path) as items:
            yield from islice(items, count)
    except OSError:
        return


def _desktop(directory):
    for entry in _entries(directory, 512):
        if not entry.name.endswith(".desktop") or not Path(entry.path).is_file():
            continue
        try:
            parser = configparser.ConfigParser(interpolation=None, strict=False)
            with open(entry.path, encoding="utf-8") as handle:
                parser.read_string(handle.read(65536))
            group = parser["Desktop Entry"]
            if group.get("Type") != "Application" or any(
                group.getboolean(flag, False) for flag in ("NoDisplay", "Hidden", "Terminal")
            ):
                continue
            command, *args = shlex.split(group["Exec"])
            if not (NAME.fullmatch(command) or os.path.isabs(command)):
                continue
            if any(arg not in ("%U", "%u", "%F", "%f") for arg in args):
                continue
            if shutil.which(command):
                yield command, group["Name"][:100]
        except (ValueError, KeyError, configparser.Error, OSError):
            continue


def _environments():
    exe = conda_executable()
    if not exe:
        return {}
    try:
        output = subprocess.run(
            [exe, "env", "list", "--json"], capture_output=True, text=True, timeout=6, check=True
        )
        data = json.loads(output.stdout)
        if not isinstance(data, dict) or not isinstance(data.get("envs"), list):
            return {}
        paths = [Path(p) for p in data["envs"][:256] if isinstance(p, str) and os.path.isabs(p)]
        root = str(data.get("root_prefix") or Path(exe).parent.parent)
        return {("base" if str(p) == root else p.name): p for p in paths if NAME.fullmatch(p.name)}
    except (OSError, ValueError, subprocess.SubprocessError):
        return {}


def _modules():
    found = set()
    todo = [(d, "") for d in _directories(os.environ.get("MODULEPATH", ""))]
    for _ in range(160):
        if not todo or len(found) >= 800:
            break
        folder, prefix = todo.pop(0)
        for e in _entries(folder, 256):
            if not NAME.fullmatch(e.name):
                continue
            try:
                if e.is_dir(follow_symlinks=False) and prefix.count("/") < 3:
                    todo.append((Path(e.path), prefix + e.name + "/"))
                elif e.is_file(follow_symlinks=False):
                    found.add(prefix + e.name.removesuffix(".lua"))
            except OSError:
                continue
    return sorted(found)[:800]


@lru_cache(maxsize=32)
def _discover(source: str, selection: str, bucket: int):
    result = {"options": [], "apps": []}
    titles = {}
    if source == "system":
        dirs = [Path(os.getenv("XDG_DATA_HOME") or Path.home() / ".local/share")]
        dirs += _directories(os.getenv("XDG_DATA_DIRS") or "/usr/local/share:/usr/share")
        for d in dirs[:8]:
            for cmd, name in _desktop(d / "applications"):
                titles.setdefault(cmd, name)
        bins = _directories(os.environ.get("PATH", ""))
    elif source == "conda":
        envs = _environments()
        result["options"] = sorted(envs)
        bins = [envs[selection] / "bin"] if selection in envs else []
    elif source == "module":
        if not selection:
            result["options"] = _modules()
            return result
        modules = validate_module_names([s.strip() for s in selection.split(",")])
        env = module_environment(modules)
        bins = _directories(env.get("PATH", ""))
        bins = [p for p in bins if p not in _directories(os.environ.get("PATH", ""))]
    else:
        raise ValueError("Unknown application source")
    for folder in bins:
        for e in _entries(folder, 3000):
            if (source == "system" and e.name not in GUI) or not NAME.fullmatch(e.name):
                continue
            try:
                if e.is_file() and os.access(e.path, os.X_OK):
                    titles.setdefault(e.name, GUI.get(e.name, e.name))
            except OSError:
                continue
    result["apps"] = [
        {"command": c, "title": titles[c]}
        for c in sorted(titles, key=lambda x: (x not in GUI, titles[x].casefold()))[:600]
    ]
    return result


def discover(source: str, selection: str = "", *, refresh=False):
    if refresh:
        _discover.cache_clear()
    return _discover(source, selection, int(time.monotonic() // 120))
