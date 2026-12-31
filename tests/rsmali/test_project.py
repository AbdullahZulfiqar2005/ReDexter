import json
from pathlib import Path

import pytest

from redexter.rsmali.cli import main

SOURCE = Path(__file__).resolve().parents[2] / "fixtures/rsmali/Counter.smali"


@pytest.fixture
def workspace(tmp_path):
    root = tmp_path / "work"
    assert main(["open", str(SOURCE), "--out", str(root)]) == 0
    return root, root / "view/Counter.rsm", tmp_path / "export"


def test_session(workspace, capsys):
    root, view, out = workspace
    original = SOURCE.read_bytes()
    assert main(["check", str(root)]) == 0
    assert main(["export", str(root), "--out", str(out)]) == 0
    assert (out / SOURCE.name).read_bytes() == original
    view.write_bytes(view.read_bytes().replace(b"+ 1", b"+ 2"))
    assert main(["diff", str(root)]) == 0
    diff = capsys.readouterr().out
    assert "-    add-int/lit8 v0, p0, 0x1" in diff
    assert "+    add-int/lit8 v0, p0, 0x2" in diff
    assert main(["export", str(root), "--out", str(out)]) == 2
    assert (out / SOURCE.name).read_bytes() == original
    edited = out.with_name("edited")
    assert main(["export", str(root), "--out", str(edited)]) == 0
    assert (edited / SOURCE.name).read_bytes() == original.replace(b"0x1", b"0x2")
    assert main(["open", str(SOURCE), "--out", str(root)]) == 2
    assert (root / "original/Counter.smali").read_bytes() == original == SOURCE.read_bytes()


def test_invalid_undo(workspace, capsys):
    root, view, out = workspace
    baseline = view.read_bytes()
    bad = baseline.replace(b"+ 1", b"+ 200")
    view.write_bytes(bad)
    assert main(["export", str(root), "--out", str(out)]) == 2
    assert "view line 4" in capsys.readouterr().err
    assert not out.exists()
    for _ in range(2):
        assert main(["undo", str(root)]) == 0
        assert view.read_bytes() == baseline
    assert [p.read_bytes() for p in view.parent.glob("undo-*")] == [bad]


@pytest.mark.parametrize("name", ["maps/source.json", "original/Counter.smali", "project.json"])
def test_stale_data(workspace, name):
    root, view, out = workspace
    path = root / name
    path.write_bytes(path.read_bytes() + b" ")
    assert main(["export", str(root), "--out", str(out)]) == 2
    assert not out.exists()


@pytest.mark.parametrize("bad", ["../some.smali", "/some.smali", ".", "bad", 1, None])
def test_manifest(workspace, bad):
    root, view, out = workspace
    (root / "project.json").write_text(json.dumps({"name": bad}))
    assert main(["check", str(root)]) == 2


def test_symlinks(workspace):
    root, view, out = workspace
    out.symlink_to(root / "missing")
    assert main(["export", str(root), "--out", str(out)]) == 2
    saved = view.rename(view.with_suffix(".backup"))
    view.symlink_to(saved)
    assert main(["undo", str(root)]) == 2
    assert view.is_symlink()


def test_entry_points(capsys):
    from redexter.cli import main as installed
    assert installed(["rsmali", "coverage", str(SOURCE)]) == 0
    assert json.loads(capsys.readouterr().out)["forms_supported"] == 63
    assert main(["demo", str(SOURCE)]) == 0
    assert "sub-int v0, p0, p1" in capsys.readouterr().out


def test_preview(workspace):
    root, view, out = workspace
    view.write_bytes(view.read_bytes().replace(b"+ 1", b"+ 2"))
    page = out.with_suffix(".html")
    assert main(["preview", str(root), "--out", str(page)]) == 0
    html = page.read_text()
    assert "<mark>2</mark>" in html
    assert "0x1  # preserve" in html and "0x2  # preserve" in html
    assert '<a href="#v4">4</a>' in html
    assert main(["preview", str(root), "--out", str(page)]) == 2


def test_preview_escapes_raw_source():
    from redexter.rsmali.parser import parse
    from redexter.rsmali.preview import comparison
    doc = parse(SOURCE.read_bytes().replace(b"Counter #1", b"<script>"))
    html = comparison(doc, doc)
    assert "<script>" not in html and "&lt;script&gt;" in html
