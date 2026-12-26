import os
from pathlib import Path

VERSION = "1.0.0"
JUPYTER_WORKDECK_STATE_DIR = Path(
    os.environ.get("JUPYTER_WORKDECK_HOME", str(Path.home() / ".jupyter-workdeck"))
).expanduser().resolve()
MAX_PREVIEW_BYTES = 500_000
MAX_EDIT_BYTES = 1_000_000
MAX_INSERT_BYTES = 100_000
MAX_DIFF_BYTES = 1_000_000
MAX_TREE_ITEMS = 2000
PROTECTED_PARTS = {
    ".ssh", ".aws", ".gnupg", ".kube", ".docker", ".config",
    ".git-credentials", ".netrc"
}
SENSITIVE_FILENAMES = {
    ".xauthority", ".iceauthority", ".bash_history", ".zsh_history", ".python_history",
    ".env", ".netrc", ".npmrc", ".pypirc", ".git-credentials",
    ".gitconfig", "credentials", "config.json"
}
SENSITIVE_SUFFIXES = {".env."}
PROTECTED_PREFIXES = [
    Path("/etc"), Path("/bin"), Path("/usr"), Path("/lib"), Path("/lib64"),
    Path("/proc"), Path("/sys"), Path("/dev"), Path("/run"), Path("/boot"),
]
EDITABLE_EXTENSIONS = {
    ".py", ".md", ".txt", ".json", ".yaml", ".yml", ".toml", ".sh", ".slurm", ".sbatch",
    ".csv", ".svg", ".log", ".out", ".err", ".ini", ".cfg", ".conf", ".rst", ".tex", ".html", ".css", ".js", ".ts",
}
WINDOWS_RESERVED_NAMES = {"CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(1,10)), *(f"LPT{i}" for i in range(1,10))}
BINARY_EXTENSIONS = {
    ".png", ".jpg", ".jpeg", ".gif", ".webp", ".pdf", ".zip", ".tar", ".gz", ".bz2", ".xz", ".npy", ".pt", ".pth", ".h5", ".hdf5", ".nc", ".parquet"
}

MAX_WORKSPACE_SCAN_ENTRIES = 5000
