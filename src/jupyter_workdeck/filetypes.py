from __future__ import annotations

from pathlib import Path

FILE_TYPES = {
    ".py": ("🐍", "Python script", "python"),
    ".ipynb": ("📓", "Jupyter notebook", "json"),
    ".md": ("📝", "Markdown document", "markdown"),
    ".txt": ("📄", "Text file", "text"),
    ".json": ("⚙️", "JSON data", "json"),
    ".yaml": ("⚙️", "YAML file", "yaml"),
    ".yml": ("⚙️", "YAML file", "yaml"),
    ".toml": ("⚙️", "TOML config", "toml"),
    ".sh": ("🐚", "Shell script", "shell"),
    ".slurm": ("🧮", "Slurm job script", "shell"),
    ".sbatch": ("🧮", "Slurm job script", "shell"),
    ".csv": ("📊", "CSV table", "csv"),
    ".tsv": ("📊", "TSV table", "csv"),
    ".log": ("📜", "Log file", "text"),
    ".out": ("📜", "Output log", "text"),
    ".err": ("📜", "Error log", "text"),
    ".html": ("🌐", "HTML document", "html"),
    ".css": ("🎨", "CSS stylesheet", "css"),
    ".js": ("🟨", "JavaScript file", "javascript"),
    ".ts": ("🟦", "TypeScript file", "typescript"),
    ".png": ("🖼️", "PNG image", "image"),
    ".jpg": ("🖼️", "JPEG image", "image"),
    ".jpeg": ("🖼️", "JPEG image", "image"),
    ".gif": ("🖼️", "GIF image", "image"),
    ".webp": ("🖼️", "WebP image", "image"),
    ".pdf": ("📕", "PDF document", "pdf"),
}

TEMPLATES = {
    "python": ("🐍", "Python script", "untitled.py", "from pathlib import Path\n\n\ndef main():\n    print('Hello from Workdeck')\n\n\nif __name__ == '__main__':\n    main()\n"),
    "markdown": ("📝", "Markdown", "untitled.md", "# Notes\n\n"),
    "text": ("📄", "Text file", "untitled.txt", ""),
    "json": ("⚙️", "JSON", "untitled.json", "{\n  \"name\": \"untitled\"\n}\n"),
    "yaml": ("⚙️", "YAML", "untitled.yaml", "name: untitled\n"),
    "slurm": ("🧮", "Slurm script", "job.slurm", "#!/bin/bash\n#SBATCH --job-name=my_job\n#SBATCH --time=01:00:00\n#SBATCH --mem=4G\n\npython script.py\n"),
    "shell": ("🐚", "Shell script", "script.sh", "#!/bin/bash\nset -euo pipefail\n\n"),
    "csv": ("📊", "CSV", "data.csv", "col1,col2\n"),
    "empty": ("📄", "Empty file", "untitled.txt", ""),
}


def describe_path(path: Path, is_dir: bool = False) -> dict:
    if is_dir:
        return {"emoji": "📁", "kind": "Folder", "lang": "folder", "icon": "folder"}
    suffix = path.suffix.lower()
    emoji, kind, lang = FILE_TYPES.get(suffix, ("📄", "File", "text"))
    icon = "file"
    if lang == "image": icon = "image"
    elif lang == "csv": icon = "table"
    elif lang in {"python", "javascript", "typescript", "shell", "html", "css"}: icon = "code"
    elif lang in {"json", "yaml", "toml"}: icon = "config"
    elif lang == "pdf": icon = "pdf"
    elif lang in {"text", "markdown"}: icon = "text"
    return {"emoji": emoji, "kind": kind, "lang": lang, "icon": icon}
