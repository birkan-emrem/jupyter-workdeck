from __future__ import annotations

import math
import os
from unittest.mock import Mock

import pytest

from jupyter_workdeck import science, slurm
from jupyter_workdeck.science import scientific_preview

CELL = "1 0 0\n0 2 0\n0 0 3"


def read(tmp_path, name, data):
    f = tmp_path / name
    f.write_text(data)
    return scientific_preview(f)


@pytest.mark.parametrize(
    "scale,mode,point",
    [
        ("1", "Direct", [1, 2, 3]),
        ("2", "Cartesian", [2, 2, 2]),
        ("-48", "Direct", [2, 4, 6]),
        ("-48", "Cartesian", [2, 2, 2]),
        ("3 2 1", "Cartesian", [3, 2, 1]),
        ("3 2 1", "Direct", [3, 4, 3]),
    ],
)
def test_native_scaling(tmp_path, monkeypatch, scale, mode, point):
    probe = Mock(side_effect=ModuleNotFoundError("missing"))
    monkeypatch.setattr(science, "import_module", probe)
    data = read(
        tmp_path,
        "MoS2.vasp",
        f"test\n{scale}\n{CELL}\nMo_pv S\n1 2\nSelective dynamics\n{mode}\n1 1 1 T F T\n0 0 0\n0 .5 0\n",
    )
    assert data["frames"][0][0][0] == "Mo"
    assert data["frames"][0][0][1:] == pytest.approx(point)
    assert data["selective"] and all(data["pbc"])
    probe.assert_not_called()


@pytest.mark.parametrize("species", ["Si", "C", "Mo"])
def test_changing_cell_and_partial_frame(tmp_path, species):
    def frame(scale):
        return (
            f"{species}\n{scale}\n{CELL}\n{species}\n2\nDirect configuration= 1\n1 1 1\n.5 .5 .5\n"
        )

    text = frame(1) + frame(3) + "Direct configuration= 3\n0 0 0\n"
    data = read(tmp_path, "XDATCAR", text)
    assert data["limited"]
    assert len(data["frames"]) == len(data["cells"]) == 2
    assert data["cells"][1][1][1] == 6
    assert data["frames"][1][1] == [species, 1.5, 3, 4.5]


@pytest.mark.parametrize("scale", ["0", "inf", "NaN", "1 2", "-1 1 1"])
def test_bad_scale(tmp_path, scale):
    assert read(tmp_path, "POSCAR", f"title\n{scale}\n{CELL}\nSi\n1\nD\n0 0 0")["view"] == "notice"


def test_unknown_names(tmp_path):
    data = read(tmp_path, "CONTCAR", f"unknown\n1\n{CELL}\n1\nDirect\n0 0 0")
    assert data["frames"][0][0][0] == "X" and "X" in data["note"]


def test_extxyz_header(tmp_path):
    data = read(tmp_path, "sheet.extxyz", '1\nLattice="1 0 0 0 1 0 0 0 12" pbc="T T F"\nC 1 2 3\n')
    assert data["cell"][2][2] == 12 and data["pbc"] == [True, True, False]


def test_xyz_frame_limits(tmp_path):
    s = "1\ncomment\nH 0 0 0\n"
    assert not read(tmp_path, "demo.xyz", s * 60)["limited"]
    assert read(tmp_path, "demo.xyz", s * 61)["limited"]
    assert read(tmp_path, "demo.xyz", s + "2\nincomplete\nH 1 2 3\n")["frames"] == [
        [["H", 0, 0, 0]]
    ]
    for count in (100000, 100001):
        data = read(tmp_path, "grid.xyz", f"{count}\n\n" + "H 1 1 1\n" * count)
        if count == 100000:
            assert len(data["frames"][0]) == count
        else:
            assert data["view"] == "notice"


def test_pdb_metadata(tmp_path):
    row = "ATOM      1  CA BALA A   1       8.000  -2.250   4.500  1.00  0.00           C  \n"
    cell = "CRYST1   21.000   20.000   19.000  90.00  90.00 120.00 P 1           1\n"
    data = read(tmp_path, "m.pdb", cell + row * 2001)
    assert not data["limited"] and len(data["frames"][0]) == 2001
    assert data["sites"][0][0] == ["A", "ALA", "1", "CA", "B", False, "1"]
    assert data["cell"][1] == pytest.approx([-10, 10 * math.sqrt(3), 0])
    assert not any(data["pbc"])


def test_science_import_failure(tmp_path, monkeypatch):
    monkeypatch.setattr(
        science, "import_module", Mock(side_effect=ImportError("missing", name="scipy.integrate"))
    )
    data = read(tmp_path, "sample.cif", "data_empty")
    assert "scipy.integrate" in data["message"] and "System diagnostics" in data["message"]


def test_log_traces(tmp_path):
    d = read(
        tmp_path,
        "qe.out",
        " estimated scf accuracy < 2.5D-03 Ry\n total energy = -9.0 Ry\n Total force = 0.012\n",
    )
    assert [s["series"] for s in d["traces"]] == [[-9], [0.0025], [0.012]]
    assert d["series"] == [-9] and d["unit"] == "Ry"


@pytest.mark.skipif(os.name == "nt", reason="POSIX scheduler fixture")
def test_accounting_user_and_limit(monkeypatch):
    monkeypatch.setattr(slurm.shutil, "which", lambda name: name)
    rows = "1|RUNNING|batch|2|1|0:10|Unknown|0:0|job\n"
    rows += "2|COMPLETED|batch|2|1|0:20|2025-01-03T20:51:01|0:0|a|b\n" * 502
    call = Mock(return_value=rows)
    monkeypatch.setattr(slurm, "_run", call)
    history = slurm.history()
    assert history["truncated"] and len(history["jobs"]) == 500
    assert history["jobs"][0]["name"] == "a|b"
    assert "--user=" + str(os.getuid()) in call.call_args.args[0]


def test_queue_outage(monkeypatch):
    monkeypatch.setattr(slurm.shutil, "which", lambda name: name)
    monkeypatch.setenv("SLURM_JOB_ID", "39")
    monkeypatch.setattr(slurm, "_run", Mock(side_effect=RuntimeError("squeue timed out")))
    data = slurm.status()
    assert data["allocation"]["JOB_ID"] == "39"
    assert data["queue_error"] == "squeue timed out" and data["jobs"] == []
