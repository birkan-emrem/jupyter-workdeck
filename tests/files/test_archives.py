from __future__ import annotations

import io
import tarfile
import zipfile

import pytest

from jupyter_workdeck import archives


@pytest.mark.parametrize("name", ["data.tar", "data.tar.gz", "data.tgz"])
def test_tar(tmp_path, name):
    f = tmp_path / name
    with tarfile.open(f, "w:" if name.endswith(".tar") else "w:gz") as bundle:
        for path in ["data/sample.xyz", "../skip", ".ssh/something"]:
            info = tarfile.TarInfo(path)
            info.size = 5
            bundle.addfile(info, io.BytesIO(b"hello"))
    preview = archives.archive_preview(f)
    assert preview["entries"] == [["data/sample.xyz", "File", 5]]
    assert preview["hidden"] == 2
    assert list(tmp_path.iterdir()) == [f]


def test_zip(tmp_path, monkeypatch):
    f = tmp_path / "data.zip"
    with zipfile.ZipFile(f, "w", compression=zipfile.ZIP_DEFLATED) as z:
        z.writestr("folder/", b"")
        z.writestr("folder/demo.txt", b"x" * 1024)
        z.writestr("more.txt", b"y")
    monkeypatch.setattr(archives, "MAX_ENTRIES", 2)
    result = archives.archive_preview(f)
    assert result["limited"] and len(result["entries"]) == 2
    assert result["entries"][1] == ["folder/demo.txt", "File", 1024]
    monkeypatch.setattr(archives, "MAX_DIRECTORY", 4)
    assert archives.archive_preview(f)["view"] == "notice"


@pytest.mark.parametrize("name", ["bad.tgz", "bad.tar", "bad.zip"])
def test_bad_archive(tmp_path, name):
    f = tmp_path / name
    f.write_bytes(b"bad file")
    assert archives.archive_preview(f)["view"] == "notice"
