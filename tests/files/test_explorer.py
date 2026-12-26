"""Portable fixtures for the authenticated preview pipeline."""

from __future__ import annotations

import json
import zipfile

import pytest

from jupyter_workdeck import paging
from jupyter_workdeck.inspector import inspect_file
from jupyter_workdeck.security import SecurityContext


def inspect(path, mode="open", **kw):
    result = inspect_file(path, SecurityContext(path.parent), {"inspector": mode, **kw})
    json.dumps(result, allow_nan=False)
    return result


def make(root, name, content):
    p = root / name
    p.write_text(content, encoding="utf-8")
    return p


@pytest.mark.parametrize(
    "filename,content,expected",
    [
        ("survey.csv", 'age;city\n25;"Paris"\n41;"New York"\n', "New York"),
        ("sample.tsv", "cost\tyear\n1\t2023\n2\t2024\n", "2024"),
        ("records.jsonl", '{"a":2,"b":3}\n{"a":7,"b":8}\n', "8"),
        ("records.json", '[{"a":2,"b":3},{"a":7,"b":8}]', "8"),
        ("md.xvg", '@ s0 legend "Temp"\n0 300\n1 298\n', "298"),
        ("tutorial.ener", "# Step Nr. Time[fs] ....\n1 2 3 4 5 6 7\n2 3 4 5 6 7 8\n", "8"),
        ("log.lammps", "LAMMPS\nStep Temp PotEng\n1 300 -2\n2 301 -3\nLoop time of 1\n", "-3"),
        ("DOSCAR", "header\n" * 5 + "5 -5 2 0 1\n0 1 2\n1 2 4\n", "4"),
        ("EIGENVAL", "header\n" * 5 + "12 1 2\n\n0 0 0 1\n1 -3 2\n2 -2 0\n", "0"),
    ],
)
def test_data(tmp_path, filename, content, expected):
    p = make(tmp_path, filename, content)
    data = inspect(p)["viewer"]["table"]
    assert data["rows"][-1][-1] == expected
    assert inspect(p, "raw")["text"] == content


def test_limits(tmp_path):
    p = make(tmp_path, "full.csv", "x,y\n" + "1,2\n" * 5000)
    d = inspect(p)["viewer"]["table"]
    assert d["limited"] and len(d["rows"]) == 2000
    p = make(tmp_path, "full.csv", "a,b\n" + ("q" * 700 + ",word\n") * 2000)
    d = inspect(p)["viewer"]["table"]
    assert d["limited"] and len(d["rows"][0][0]) == 512


@pytest.mark.parametrize(
    "name,line,expected",
    [
        ("OUTCAR.1", "free energy TOTEN = -123.456 eV", -123.456),
        ("pw.txt", "! total energy = -13 Ry", -13),
        ("train.log", "epoch 2 train_loss: 0.123 val_loss: 0.55", 0.123),
        ("results.txt", "FINAL SINGLE POINT ENERGY    -456.789", -456.789),
        ("gmx.log", "Potential Energy = -4.5e+02", -450),
        ("calc.out", "ENERGY| Total FORCE_EVAL ( QS ) energy [a.u.]: -3.1", -3.1),
        ("g16.out", " SCF Done: E(RB3LYP) = -12.56 A.U.", -12.56),
    ],
)
def test_log_signals(tmp_path, name, line, expected):
    p = make(tmp_path, name, line + "\n")
    assert inspect(p)["series"] == [expected]


def test_atomic_blocks(tmp_path):
    p = make(
        tmp_path,
        "pw.out",
        "number of atoms/cell = 2\n! total energy = -10 Ry\nATOMIC_POSITIONS (bohr)\nHe 0 0 0\nH 1 2 3\nATOMIC_POSITIONS (bohr)\nHe 3 0 0\n",
    )
    result = inspect(p)
    assert result["viewer"]["positions"]["frames"][0][1][1] == pytest.approx(0.52917721)
    p = make(
        tmp_path,
        "OUTCAR",
        "NIONS = 1\nVRHFIN =C:\nions per type = 1\nPOSITION   TOTAL-FORCE (eV/Angst)\n------------\n1 2 3 0 0 0\n----------\n",
    )
    assert inspect(p)["frames"][0][0] == ["C", 1, 2, 3]


def test_incremental(tmp_path):
    p = make(
        tmp_path,
        "data.xyz",
        "".join(f"1\nsample\nC {i} 0 0\n" for i in range(80)) + "3\nwaiting\nC 0 0 0\n",
    )
    d = inspect(p)
    assert d["limited"] and len(d["frames"]) == 60 and d["frames"][-1][0][1] == 79


def test_dump(tmp_path):
    p = make(
        tmp_path,
        "traj.lammpstrj",
        "ITEM: TIMESTEP\n1\nITEM: NUMBER OF ATOMS\n2\nITEM: BOX BOUNDS pp pp ff\n0 10\n-1 1\n0 8\nITEM: ATOMS id element xs ys zs\n2 O .1 .2 .3\n1 Na .5 .5 .5\n",
    )
    result = inspect(p)
    assert result["frames"][0][0] == ["Na", 5, 0, 4]
    assert result["pbc"] == [True, True, False]


def test_gro(tmp_path):
    p = make(
        tmp_path, "sample.gro", "sample\n1\n    1SOL     OW    1   0.100   0.250   0.300\n1 2 3\n"
    )
    result = inspect(p)
    assert result["frames"][0][0] == ["O", 1, 2.5, 3]
    assert result["cell"][1][1] == 20


@pytest.mark.parametrize("ext", ["XTC", "TRR", "DCD"])
def test_mdtraj(tmp_path, ext):
    md = pytest.importorskip("mdtraj")
    np = pytest.importorskip("numpy")
    p = tmp_path / ("frames." + ext.lower())
    with getattr(md.formats, ext + "TrajectoryFile")(str(p), "w") as f:
        f.write(np.ones((65, 2, 3), dtype="f"))
    make(
        tmp_path,
        "test.gro",
        "sample\n2\n    1SOL     OW    1   0.100   0.250   0.300\n    1SOL     HW    2   0.200   0.450   0.400\n1 2 3\n",
    )
    d = inspect(p, topology="test.gro")
    assert d["frameOffset"] == 5 and len(d["frames"]) == 60
    assert d["frames"][-1][0][0] == "O" and d["frames"][0][0][1] == (1 if ext == "DCD" else 10)
    assert "notice" in inspect(p, topology="../other.gro")["viewer"]


@pytest.mark.parametrize(
    "name,scale", [("CHGCAR", 0.125), ("LOCPOT", 1), ("ELFCAR", 1), ("PARCHG.1", 0.125)]
)
def test_volume(tmp_path, name, scale):
    pytest.importorskip("numpy")
    p = make(
        tmp_path,
        name,
        "Example\n1\n2 0 0\n0 2 0\n0 0 2\nH\n1\nDirect\n0 0 0\n\n2 2 2\n0 1 2 3 4 5 6 7\naugmentation occupancies\n",
    )
    v = inspect(p)["viewer"]["volume"]
    assert v["values"] == pytest.approx([x * scale for x in [0, 4, 2, 6, 1, 5, 3, 7]])
    assert v["max"] == pytest.approx(7 * scale)
    pytest.importorskip("skimage")
    mesh = inspect(p, "surface", level=3.5 * scale)
    assert mesh["faces"] and len(mesh["atoms"]) == 1


def test_cube_xsf(tmp_path):
    pytest.importorskip("numpy")
    p = make(
        tmp_path, "volume.cube", "one\ntwo\n0 0 0 0\n2 1 0 0\n2 0 1 0\n2 0 0 1\n0 1 2 3 4 5 6 7\n"
    )
    volume = inspect(p)["viewer"]["volume"]
    assert volume["values"] == list(range(8))
    assert volume["cell"][0][0] == pytest.approx(2 * 0.52917721)
    p = make(
        tmp_path,
        "volume.xsf",
        "BEGIN_DATAGRID_3D_test\n2 2 2\n0 0 0\n1 0 0\n0 1 0\n0 0 1\n0 1 2 3 4 5 6 7\nEND_DATAGRID_3D\n",
    )
    assert inspect(p)["viewer"]["volume"]["max"] == 7
    p.write_text("BEGIN_DATAGRID_3D_test\n2000 2000 2000\n0 0 0\n1 0 0\n0 1 0\n0 0 1\n")
    assert "notice" in inspect(p)["viewer"]


def test_sheet(tmp_path):
    lib = pytest.importorskip("openpyxl")
    book = lib.Workbook()
    sheet = book.active
    sheet.append(["Name", "Cost"])
    sheet.append(["Item", 123])
    p = tmp_path / "t.xlsx"
    book.save(p)
    assert inspect(p)["viewer"]["table"]["rows"] == [["Item", "123"]]


@pytest.mark.parametrize(
    "name,part",
    [
        ("a.docx", "word/document.xml"),
        ("b.pptx", "ppt/slides/slide1.xml"),
        ("c.odt", "content.xml"),
    ],
)
def test_document(tmp_path, name, part):
    pytest.importorskip("defusedxml")
    p = tmp_path / name
    with zipfile.ZipFile(p, "w") as f:
        f.writestr(part, "<doc><p>Title</p><p>Hello</p></doc>")
    assert "Hello" in inspect(p)["viewer"]["document"]


@pytest.mark.parametrize(
    "ext,content",
    [("json", '{"label":"Earth"}'), ("xml", "<a>Earth</a>"), ("yaml", "label: Earth")],
)
def test_tree(tmp_path, ext, content):
    pytest.importorskip("yaml" if ext == "yaml" else "defusedxml")
    p = make(tmp_path, "data." + ext, content)
    assert "Earth" in str(inspect(p)["viewer"]["tree"])


def test_numpy(tmp_path):
    np = pytest.importorskip("numpy")
    p = tmp_path / "roll.npy"
    np.save(p, np.arange(30).reshape(2, 3, 5))
    assert inspect(p)["viewer"]["table"]["rows"][2][4] == "14"


def test_hdf(tmp_path):
    h5 = pytest.importorskip("h5py")
    p = tmp_path / "a.h5"
    with h5.File(p, "w") as f:
        f["nested/signal"] = [1, 2, 3]
        f["link"] = h5.ExternalLink("other.h5", "test")
    assert inspect(p, dataset="nested/signal")["viewer"]["table"]["rows"][2] == ["3"]
    assert "notice" in inspect(p, dataset="link")["viewer"]


def test_nc(tmp_path):
    nc = pytest.importorskip("netCDF4")
    p = tmp_path / "a.nc"
    with nc.Dataset(p, "w") as f:
        f.createDimension("i", 2)
        f.createVariable("x", "i4", ("i",))[:] = [2, 3]
    assert inspect(p, dataset="x")["viewer"]["table"]["rows"] == [["2"], ["3"]]


def test_parquet(tmp_path):
    pq = pytest.importorskip("pyarrow.parquet")
    arrow = pytest.importorskip("pyarrow")
    p = tmp_path / "data.parquet"
    pq.write_table(arrow.table({"name": ["a", "b"], "cost": [3, 4]}), p)
    assert inspect(p)["viewer"]["table"]["rows"][-1] == ["b", "4"]


def test_pages(tmp_path):
    text = "α" * 40000 + "\n第二行\n" + "ü" * 30000
    p = make(tmp_path, "text", text)
    offset = 0
    value = ""
    while offset < len(text.encode()):
        d = inspect(p, "raw", offset=offset)
        assert d["end"] > offset
        offset = d["end"]
        value += d["text"]
    assert value == text
    d = inspect(p, "raw", direction="tail")
    assert text.endswith(d["text"])
    assert inspect(p, "line", line=2)["offset"] == 80001


def test_seek(tmp_path):
    p = make(tmp_path, "big", ("a" * 4095 + "\n") * 1100)
    d = inspect(p, "line", line=1050)
    assert d["more"] and d["offset"] == paging.SCAN
    assert (
        inspect(p, "line", line=1050, current=d["current"], offset=d["offset"])["offset"]
        == 1049 * 4096
    )


def test_scoped(tmp_path):
    p = make(tmp_path, "safe.txt", "hello")
    other = make(tmp_path, ".env", "protected")
    for mode in ("open", "raw", "hex", "git", "line", "surface"):
        with pytest.raises(PermissionError):
            inspect(other, mode)
    for path in (other, tmp_path.parent / "outside"):
        with pytest.raises(PermissionError):
            inspect(p, "compare", other=str(path))
    p.write_text("password=" + "placeholder\n")
    assert "placeholder" not in inspect(p, "raw")["text"]
    with pytest.raises(ValueError):
        inspect(p, "hex")


def test_changes(tmp_path):
    a = make(tmp_path, "one.txt", "before\n")
    b = make(tmp_path, "two.txt", "after\n")
    assert inspect(a, "compare", other=str(b))["rows"] == [["replace", 1, "before", 1, "after"]]
    a = tmp_path / "a"
    a.mkdir()
    b = tmp_path / "b"
    b.mkdir()
    make(a, "sample", "123")
    make(b, "sample", "456")
    make(b, ".env", "hidden")
    assert inspect(a, "compare", other=str(b))["rows"] == [["sample", 3, 3, "Different"]]


def test_follow_large_csv(tmp_path):
    p = make(tmp_path, "cases.csv", "time,value\n" + ("2001,10\n" * 260000) + "2026,16\n")
    d = inspect(p, tail=True)["viewer"]["table"]
    assert d["limited"] and d["columns"] == ["time", "value"]
    assert d["rows"][-1] == ["2026", "16"]


def test_repeated_headers_and_threaded_log(tmp_path):
    p = make(tmp_path, "worker.txt", "ENERGY| Total FORCE_EVAL ( QS ) energy [a.u.]: -3.1\n")
    assert inspect(p)["series"] == [-3.1]
    p = make(tmp_path, "records.csv", 'city,visitor\n"Paris, France",100\n"New\nYork",50\n')
    assert inspect(p)["viewer"]["table"]["rows"][-1] == ["New\nYork", "50"]


def test_topology_mismatch(tmp_path):
    md = pytest.importorskip("mdtraj")
    np = pytest.importorskip("numpy")
    p = tmp_path / "example.xtc"
    with md.formats.XTCTrajectoryFile(str(p), "w") as f:
        f.write(np.ones((2, 2, 3), dtype="f"))
    make(tmp_path, "one.gro", "sample\n1\n    1SOL     OW    1   0.100   0.250   0.300\n1 2 3\n")
    assert "counts differ" in inspect(p, topology="one.gro")["viewer"]["notice"]


def test_topology_outside(tmp_path):
    p = make(tmp_path, "example.xtc", "placeholder")
    assert "notice" in inspect(p, topology="../other.gro")["viewer"]


def test_git_changes(tmp_path):
    porcelain = pytest.importorskip("dulwich.porcelain")
    p = make(tmp_path, "result.txt", "initial\n")
    with porcelain.init(tmp_path) as repo:
        porcelain.add(repo, paths=[str(p)])
        porcelain.commit(
            repo,
            message=b"Example",
            author=b"Test <test@example.invalid>",
            committer=b"Test <test@example.invalid>",
        )
    p.write_text("next\n")
    assert inspect(p, "git")["status"] == "Modified"
    result = inspect_file(tmp_path, SecurityContext(tmp_path), {"inspector": "git"})
    assert result["changes"] == [["result.txt", "Modified"]]


def test_mdrun_blocks(tmp_path):
    p = make(
        tmp_path,
        "md.log",
        "Energies (kJ/mol)\n"
        + "".join(f"{h:>15}" for h in ["Potential", "Kinetic En.", "Total Energy", "Temperature"])
        + "\n -10 3 -7 298\n",
    )
    d = inspect(p)
    assert d["traces"][0]["series"] == [-10]
    assert d["traces"][-1]["unit"] == "K"


def test_vasprun(tmp_path):
    p = make(
        tmp_path,
        "vasprun.xml",
        '<modeling><calculation><scstep><energy><i name="e_fr_energy">-22</i></energy></scstep><energy><i name="e_fr_energy">-20</i></energy></calculation><calculation>',
    )
    assert inspect(p)["series"] == [-20]
