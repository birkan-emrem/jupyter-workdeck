from __future__ import annotations

from pathlib import Path

from .security import SecurityContext, WorkdeckSecurityError, check_insert_file


def py_string_literal(text: str) -> str:
    return repr(text)


def path_code(path: str | Path) -> str:
    return "from pathlib import Path\n\npath = Path(" + repr(str(path)) + ")\npath"


DIRECT_CODE_EXTENSIONS = {".py"}
DIRECT_EXECUTABLE_EXTENSIONS = {".sh", ".slurm", ".sbatch"}
DIRECT_STRING_EXTENSIONS = {
    ".md", ".txt", ".json", ".yaml", ".yml", ".toml", ".ini", ".cfg", ".conf", ".rst", ".tex"
}
LOADER_ONLY_EXTENSIONS = {
    ".csv", ".tsv", ".pdf", ".png", ".jpg", ".jpeg", ".gif", ".webp", ".tiff", ".tif",
    ".ipynb", ".parquet", ".h5", ".hdf5", ".nc", ".netcdf", ".zarr", ".npy", ".npz",
    ".pkl", ".pickle", ".pt", ".pth", ".zip", ".tar", ".gz", ".bz2", ".xz", ".7z"
}


def is_direct_content_allowed(path: str | Path) -> bool:
    suffix = Path(path).suffix.lower()
    return suffix in DIRECT_CODE_EXTENSIONS | DIRECT_EXECUTABLE_EXTENSIONS | DIRECT_STRING_EXTENSIONS


def direct_content_policy(path: str | Path) -> str:
    suffix = Path(path).suffix.lower()
    if suffix in DIRECT_CODE_EXTENSIONS:
        return "code"
    if suffix in DIRECT_EXECUTABLE_EXTENSIONS:
        return "executable"
    if suffix in DIRECT_STRING_EXTENSIONS:
        return "string"
    return "blocked"


def load_snippet(path: str | Path) -> str:
    p = Path(path)
    s = p.suffix.lower()
    q = repr(str(p))
    if s == ".csv":
        return f"from pathlib import Path\nimport pandas as pd\n\ncsv_path = Path({q})\ndf = pd.read_csv(csv_path)\ndf.head()"
    if s == ".tsv":
        return f"from pathlib import Path\nimport pandas as pd\n\ntsv_path = Path({q})\ndf = pd.read_csv(tsv_path, sep='\\t')\ndf.head()"
    if s in {".png", ".jpg", ".jpeg", ".gif", ".webp", ".tiff", ".tif"}:
        return f"from pathlib import Path\nfrom IPython.display import Image, display\n\nimage_path = Path({q})\ndisplay(Image(filename=str(image_path)))"
    if s == ".pdf":
        return f"from pathlib import Path\nfrom IPython.display import IFrame, display\n\npdf_path = Path({q})\ndisplay(IFrame(src=str(pdf_path), width='100%', height=600))"
    if s == ".json":
        return f"from pathlib import Path\nimport json\n\njson_path = Path({q})\ndata = json.loads(json_path.read_text(encoding='utf-8'))\ndata"
    if s in {".yaml", ".yml"}:
        return f"from pathlib import Path\nimport yaml\n\nyaml_path = Path({q})\ndata = yaml.safe_load(yaml_path.read_text(encoding='utf-8'))\ndata"
    if s == ".ipynb":
        return f"from pathlib import Path\nimport json\n\nnotebook_path = Path({q})\nnotebook = json.loads(notebook_path.read_text(encoding='utf-8'))\nlen(notebook.get('cells', [])), notebook.get('metadata', {{}}).keys()"
    if s in {".log", ".out", ".err"}:
        return f"from pathlib import Path\n\nlog_path = Path({q})\ntext = log_path.read_text(encoding='utf-8', errors='replace')\nprint(text[-4000:])"
    if s == ".parquet":
        return f"from pathlib import Path\nimport pandas as pd\n\nparquet_path = Path({q})\ndf = pd.read_parquet(parquet_path)\ndf.head()"
    if s in {".npy", ".npz"}:
        return f"from pathlib import Path\nimport numpy as np\n\narray_path = Path({q})\ndata = np.load(array_path, allow_pickle=False)\ndata"
    if s in {".h5", ".hdf5"}:
        return f"from pathlib import Path\nimport h5py\n\nh5_path = Path({q})\nwith h5py.File(h5_path, 'r') as f:\n    print(list(f.keys()))"
    return f"from pathlib import Path\n\npath = Path({q})\ntext = path.read_text(encoding='utf-8', errors='replace')\nprint(text[:4000])"


def file_content_for_cell(path: str | Path, ctx: SecurityContext) -> str:
    p = Path(path).expanduser().resolve()
    check_insert_file(p, ctx)
    policy = direct_content_policy(p)
    if policy == "blocked":
        raise WorkdeckSecurityError(
            f"Direct content insertion is not appropriate for {p.suffix or 'this file type'}. Use a load snippet or Path(...) instead."
        )
    text = p.read_text(encoding="utf-8", errors="replace")
    if policy in {"code", "executable"}:
        return text
    var = "content"
    suffix = p.suffix.lower()
    if suffix == ".json":
        var = "json_text"
    elif suffix in {".yaml", ".yml"}:
        var = "yaml_text"
    elif suffix == ".toml":
        var = "toml_text"
    elif suffix == ".md":
        var = "markdown_text"
    return f"from pathlib import Path\n\n{var} = " + py_string_literal(text) + f"\n\nprint({var}[:4000])"
