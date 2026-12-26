"""Scientific file and Slurm adapters. Tests never contact a scheduler."""

import json
from dataclasses import replace
from unittest.mock import Mock

import pytest

from jupyter_workdeck import slurm
from jupyter_workdeck.preview import preview_file
from jupyter_workdeck.security import SecurityContext, WorkdeckSecurityError


@pytest.fixture
def ctx(tmp_path, monkeypatch):
    monkeypatch.setattr(slurm, "_CONFIRM", {})
    monkeypatch.setattr(
        slurm, "_run", Mock(side_effect=AssertionError("Unexpected scheduler call"))
    )
    return SecurityContext(
        tmp_path, session_id="demo", scopes=frozenset({"jobs.read", "jobs.control"})
    )


def check(ctx, name, content):
    p = ctx.safe_root / name
    p.write_text(content, encoding="utf-8")
    out = preview_file(p, ctx)
    assert out["kind"] == "science"
    json.dumps(out, allow_nan=False)
    return out


@pytest.mark.parametrize(
    "filename,line,unit,number",
    [
        ("pw.out", "!    total energy = -9.325D+01 Ry", "Ry", -93.25),
        ("test.scf", "estimated scf accuracy < 2.45E-9 Ry", "Ry", 2.45e-9),
        ("OUTCAR", "free  energy   TOTEN  =  -124.921 eV", "eV", -124.921),
        ("OSZICAR", "    1 F= -.824D+02 E0= -.823D+02", "eV", -82.4),
        ("run.log", "DAV:  1  -0.812E+02  -1.11", "eV", -81.2),
    ],
)
def test_energy_log(ctx, filename, line, unit, number):
    out = check(ctx, filename, (line + "\n") * 2010)
    assert out["unit"] == unit and out["limited"]
    assert out["series"] == [number] * 2000 and out["offset"] == 11


def test_directives_and_no_export(ctx):
    out = check(ctx, "test.sbatch", "#!/bin/sh\n#SBATCH --nodes=2\n#SBATCH --export=FOO=BAR\n")
    assert out["rows"] == [["--nodes", "2", ""]]


def test_trajectory(ctx):
    xyz = "2\nframe\nMo 0 0 1\nS 1 0 0\n"
    out = check(ctx, "movie.xyz", xyz * 73)
    assert out["limited"] and len(out["frames"]) == 60
    assert out["frames"][0][0] == ["Mo", 0, 0, 1]
    out = check(
        ctx,
        "molecule.pdb",
        (
            "MODEL        1\nATOM      1  CA  ALA A   1       8.000  -2.250   4.500  1.00  0.00           C  \nENDMDL\n"
        )
        * 2,
    )
    assert out["frames"] == [[["C", 8, -2.25, 4.5]]] * 2


@pytest.mark.parametrize(
    "text",
    ["1\nx\nC nan 1 0\n", "42000\n", "1\nx\nC 0 1\n", "1\nProperties=pos:R:3:species:S:1\n0 1 2 H"],
)
def test_invalid_structure(ctx, text):
    assert check(ctx, "bad.xyz", text)["view"] == "notice"


@pytest.mark.parametrize(
    "filename,fmt", [("unit.cif", "cif"), ("POSCAR", "vasp"), ("XDATCAR", "vasp-xdatcar")]
)
def test_periodic(ctx, filename, fmt):
    ase = pytest.importorskip("ase")
    io = pytest.importorskip("ase.io")
    p = ctx.safe_root / filename
    atoms = ase.Atoms("Si", positions=[[1, 2, 3]], cell=[5, 5, 5], pbc=True)
    io.write(p, [atoms, atoms] if filename == "XDATCAR" else atoms, format=fmt)
    data = preview_file(p, ctx)
    assert data["view"] == "atoms", data
    assert len(data["frames"]) == (2 if filename == "XDATCAR" else 1)
    assert data["frames"][0][0][1:] == pytest.approx([1, 2, 3])


def test_array_sample(ctx):
    np = pytest.importorskip("numpy")
    p = ctx.safe_root / "sample.npy"
    np.save(p, np.arange(30000))
    data = preview_file(p, ctx)
    assert data["limited"] and len(data["series"]) <= 800
    np.save(p, np.array([1.0, np.nan, np.inf]))
    assert preview_file(p, ctx)["series"] == [1.0, None, None]
    np.save(p, np.array([None], dtype=object))
    assert preview_file(p, ctx)["view"] == "notice"


def test_hdf_metadata(ctx):
    h5 = pytest.importorskip("h5py")
    p = ctx.safe_root / "sample.h5"
    with h5.File(p, "w") as f:
        f.create_dataset("coordinates", (400000, 3), "f")
        f["other"] = h5.ExternalLink("missing.h5", "/external")
    assert preview_file(p, ctx)["rows"] == [["coordinates", "(400000, 3)", "float32"]]


def test_nc_metadata(ctx):
    netcdf = pytest.importorskip("netCDF4")
    p = ctx.safe_root / "sample.nc"
    with netcdf.Dataset(p, "w") as ds:
        ds.createDimension("i", 8)
        ds.createVariable("pressure", "f4", ("i",))
    assert preview_file(p, ctx)["rows"] == [["pressure", "(8,)", "float32"]]


def test_jobs_fallback_and_gpu_opt_in(ctx, monkeypatch):
    monkeypatch.setattr(slurm.shutil, "which", lambda n: None)
    assert slurm.dispatch("jobs_status", {}, ctx)["available"] is False
    with pytest.raises(RuntimeError, match="GPU"):
        slurm.dispatch("jobs_gpu", {}, ctx)
    slurm._run.assert_not_called()
    monkeypatch.setattr(slurm.shutil, "which", lambda n: n == "xpu-smi")
    run = Mock(return_value="Intel GPU")
    monkeypatch.setattr(slurm, "_run", run)
    assert slurm.dispatch("jobs_gpu", {"device": "2"}, ctx)["text"] == "Intel GPU"
    run.assert_called_once_with(["xpu-smi", "stats", "-d", "2"])


def test_job_tail(ctx):
    p = ctx.safe_root / "slurm-42.out"
    p.write_text("a" * 90000 + "\n" + "line\n" * 160)
    assert slurm.tail(ctx, p.name)["text"].splitlines() == ["line"] * 120
    with pytest.raises(WorkdeckSecurityError):
        slurm.tail(ctx, "../other")
    with pytest.raises(WorkdeckSecurityError):
        slurm.tail(ctx, ".env")


def test_submit_review_and_replay(ctx, monkeypatch):
    p = ctx.safe_root / "run.sbatch"
    p.write_bytes(b"#!/bin/bash\necho hello\n")
    req = {"operation": "submit", "target": p.name}
    with pytest.raises(WorkdeckSecurityError):
        slurm.dispatch("jobs_prepare", req, replace(ctx, scopes=frozenset({"jobs.read"})))
    ticket = slurm.dispatch("jobs_prepare", req, ctx)
    assert ticket["script"].encode() == p.read_bytes()
    req["ticket"] = ticket["ticket"]
    p.write_bytes(b"#!/bin/bash\necho changed\n")
    with pytest.raises(PermissionError):
        slurm.dispatch("jobs_confirm", req, ctx)
    req["ticket"] = slurm.dispatch("jobs_prepare", req, ctx)["ticket"]
    with pytest.raises(PermissionError):
        slurm.dispatch("jobs_confirm", req, replace(ctx, session_id="different"))
    req["ticket"] = slurm.dispatch("jobs_prepare", req, ctx)["ticket"]
    slurm._run.assert_not_called()
    run = Mock(return_value="142\n")
    monkeypatch.setattr(slurm, "_run", run)
    assert "142" in slurm.dispatch("jobs_confirm", req, ctx)["message"]
    with pytest.raises(PermissionError):
        slurm.dispatch("jobs_confirm", req, ctx)
    run.assert_called_once_with(["sbatch", "--parsable"], cwd=ctx.safe_root, script=p.read_bytes())


def test_confirmation_timeout(ctx, monkeypatch):
    clock = Mock(return_value=20)
    monkeypatch.setattr(slurm, "time", Mock(monotonic=clock))
    (ctx.safe_root / "job.sh").write_bytes(b"#!/bin/sh\n")
    req = {"operation": "submit", "target": "job.sh"}
    req["ticket"] = slurm.dispatch("jobs_prepare", req, ctx)["ticket"]
    clock.return_value = 81
    with pytest.raises(PermissionError):
        slurm.dispatch("jobs_confirm", req, ctx)
    slurm._run.assert_not_called()


def test_cancellation_rechecks_ownership(ctx, monkeypatch):
    row = "33_2|RUNNING|general|16|1|gpu:1|0:10|1:00|host|test|case\n"
    run = Mock(return_value=row)
    monkeypatch.setattr(slurm, "_run", run)
    req = {"operation": "cancel", "target": "33_2"}
    response = slurm.dispatch("jobs_prepare", req, ctx)
    assert "test|case" in response["label"]
    req["ticket"] = response["ticket"]
    run.return_value = ""
    with pytest.raises(PermissionError):
        slurm.dispatch("jobs_confirm", req, ctx)
    assert all(call.args[0][:2] == ["squeue", "--me"] for call in run.call_args_list)
    run.return_value = row
    with pytest.raises(PermissionError):
        slurm.dispatch("jobs_confirm", req, ctx)
    req["ticket"] = slurm.dispatch("jobs_prepare", req, ctx)["ticket"]
    slurm.dispatch("jobs_confirm", req, ctx)
    run.assert_called_with(["scancel", "33_2"])
    with pytest.raises(ValueError):
        slurm.dispatch("jobs_prepare", {"operation": "cancel", "target": "--all"}, ctx)
