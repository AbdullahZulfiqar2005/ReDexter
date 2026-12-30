import json
from pathlib import Path

import pytest

from redexter.rsmali.cli import main
from redexter.rsmali import tree

FIX = Path(__file__).resolve().parents[2] / "fixtures/rsmali"
A = "smali/demo/Counter.smali"
B = "smali_classes2/demo/Counter.smali"
C = "smali_classes10/demo/Score.smali"


def cli(*args):
    return main(list(map(str, args)))


def put(root, name, data):
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return path


def snapshot(root):
    return {p.relative_to(root): p.read_bytes() if p.is_file() else None
            for p in root.rglob("*")}


@pytest.fixture
def sources(tmp_path):
    root = tmp_path / "input"
    for name in [A, B, C]:
        put(root, name, (FIX / Path(name).name).read_bytes())
    put(root, "assets/untouched.smali", b"\xff\x00")
    put(root, "assets/اردو.bin", b"\x00\x01")
    (root / "empty").mkdir()
    return root, tmp_path / "work", tmp_path / "out"


@pytest.fixture
def opened(sources):
    root, work, out = sources
    assert cli("open", root, "--out", work) == 0
    return sources


def view(work, name=B):
    return (work / "view" / name).with_suffix(".rsm")


def edit(work, name=B):
    path = view(work, name)
    path.write_bytes(path.read_bytes().replace(b"count + 1", b"count + 2"))


def test_partition_isolation(opened, capsys):
    root, work, out = opened
    baseline = snapshot(root)
    assert cli("export", work, "--out", out) == 0
    assert snapshot(out) == baseline
    assert cli("verify", work, out) == 0
    edit(work)
    assert cli("verify", work, out) == 2
    assert cli("export", work, "--out", out) == 2
    assert snapshot(out) == baseline
    edited = out.with_name("edited")
    assert cli("export", work, "--out", edited) == 0
    expected = dict(baseline)
    expected[Path(B)] = expected[Path(B)].replace(b"0x1", b"0x2")
    assert snapshot(edited) == expected
    assert snapshot(root) == baseline
    assert cli("verify", work, edited) == 0
    capsys.readouterr()
    assert cli("diff", work) == 0
    diff = capsys.readouterr().out
    assert B in diff and A not in diff
    assert cli("report", work) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["token_edits"] == 1 and data["device"] == "not_run"
    assert data["files"][B]["changes"][0]["after"] == "0x2"
    assert data["files"][A]["changes"] == []
    assert data["files"][C]["partition"] == "smali_classes10"


def test_select_and_recover(opened):
    root, work, out = opened
    edit(work, A)
    edit(work, B)
    assert cli("preview", work, "--file", B, "--out", out) == 0
    assert "<mark>2</mark>" in out.read_text()
    view(work).write_bytes(b"broken")
    assert cli("undo", work) == 2
    assert cli("undo", work, "--file", "../Counter.smali") == 2
    assert cli("undo", work, "--file", B) == 0
    assert view(work).read_bytes() == (FIX / "Counter.rsm").read_bytes()
    assert b"count + 2" in view(work, A).read_bytes()
    assert [p.read_bytes() for p in work.glob("undo-*")] == [b"broken"]
    assert cli("check", work) == 0


@pytest.mark.parametrize("fault", ["bad", "duplicate", "symlink", "empty", "nested"])
def test_import_failure(sources, fault):
    root, work, _ = sources
    if fault == "bad":
        put(root, C, b".class Ldemo/Score;\n.method broken")
    elif fault == "duplicate":
        put(root, "smali/elsewhere/Foo.smali", (root / A).read_bytes())
    elif fault == "symlink":
        (root / "alias").symlink_to(root / "assets")
    elif fault == "empty":
        root = root / "empty"
    else:
        work = root / "nested"
    assert cli("open", root, "--out", work) == 2
    assert not work.exists()


@pytest.mark.parametrize("fault", ["stale", "map", "extra", "missing", "symlink", "late", "manifest"])
def test_export_failure(opened, fault):
    root, work, out = opened
    if fault == "stale":
        put(work, "original/assets/اردو.bin", b"changed")
    elif fault == "map":
        put(work, "maps/" + B + ".json", b"{}")
    elif fault == "extra":
        put(work, "view/unknown.rsm", b"")
    elif fault == "missing":
        view(work).unlink()
    elif fault == "symlink":
        (work / "original/link").symlink_to(root)
    elif fault == "late":
        view(work, B).write_bytes(b"invalid edit")
    else:
        data = (work / "project.json").read_bytes()
        put(work, "project.json", data.replace(b"Counter.rsm", b"../../other"))
    before = set(out.parent.iterdir())
    assert cli("export", work, "--out", out) == 2
    assert set(out.parent.iterdir()) == before


def test_failed_write(opened, monkeypatch):
    root, work, out = opened
    save = tree._save

    def interrupted(path, data):
        if path.as_posix().endswith(B):
            raise OSError("simulated full disk")
        save(path, data)

    monkeypatch.setattr(tree, "_save", interrupted)
    assert cli("export", work, "--out", out) == 2
    assert set(out.parent.iterdir()) == {root, work}


@pytest.mark.parametrize("fault", ["extra", "missing", "resource", "symlink"])
def test_export_drift(opened, fault):
    root, work, out = opened
    assert cli("export", work, "--out", out) == 0
    if fault == "extra":
        put(out, "surprise", b"")
    elif fault == "missing":
        (out / "empty").rmdir()
    elif fault == "resource":
        put(out, "assets/اردو.bin", b"bad")
    else:
        (out / A).unlink()
        (out / A).symlink_to(root / A)
    assert cli("verify", work, out) == 2


@pytest.mark.parametrize("single", [True, False])
def test_plain_inputs(tmp_path, single, capsys):
    root = FIX / "Score.smali" if single else FIX
    work = tmp_path / "work"
    out = tmp_path / "export"
    assert cli("open", root, "--out", work) == 0
    assert cli("export", work, "--out", out) == 0
    assert cli("verify", work, out) == 0
    capsys.readouterr()
    assert cli("report", work) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["files"]["Score.smali"]["partition"] == (None if single else ".")
    put(out, "Score.smali", b"wrong")
    assert cli("verify", work, out) == 2
