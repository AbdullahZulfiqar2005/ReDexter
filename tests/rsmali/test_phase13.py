from collections import Counter
from pathlib import Path

import pytest

from redexter import apk_worker
from redexter.rsmali import tree
from redexter.rsmali.model import Invalid


def generate(tmp_path, workers=1, count=2):
    original = (Path(__file__).parents[2] / "benchmarks/phase3/Label.smali").read_bytes()
    root = tmp_path / "source"
    root.mkdir()
    for i in range(count):
        (root / f"Label{i}.smali").write_bytes(original.replace(b"Lsample/Label;", f"Lsample/Label{i};".encode()))
    stats = Counter()
    profile = {}
    fresh = tree.Tree.generate(root, tmp_path / "project", stats=stats, profile=profile, workers=workers)
    return fresh, stats, profile


def test_parallel_output_same_as_serial(tmp_path):
    fresh, stats, profile = generate(tmp_path, 2, 35)
    baseline = Counter()
    serial = tmp_path / "serial"
    tree.create_tree(tmp_path / "source", serial, stats=baseline)
    assert stats == baseline and sum(stats.values()) > 0 and profile
    assert tree.inventory(serial) == tree.inventory(fresh.root)
    for name in tree.inventory(serial)[1]:
        assert (serial / name).read_bytes() == (fresh.root / name).read_bytes()


def test_only_changed_view_is_compiled(tmp_path, monkeypatch):
    fresh, _, _ = generate(tmp_path)
    called = []
    real = fresh.select
    def select(name):
        called.append(name)
        return real(name)
    monkeypatch.setattr(fresh, "select", select)
    fresh.write(tmp_path / "unchanged")
    fresh.verify(tmp_path / "unchanged")
    assert not called
    view = fresh.root / "view/Label1.rsm"
    view.write_bytes(view.read_bytes().replace(b"Ready", b"Edited"))
    assert apk_worker.export(fresh, tmp_path, True) == 1
    assert called == ["Label1.smali", "Label1.smali"]
    for i in range(2):
        path = f"Label{i}.smali"
        before = fresh.original(path)
        assert (tmp_path / "export" / path).read_bytes() == (before.replace(b"Ready", b"Edited") if i else before)


@pytest.mark.parametrize("path", ["maps/Label0.smali.json", "original/Label0.smali", "view/Label0.rsm"])
def test_modified_generated_inputs_rejected(tmp_path, path):
    fresh, _, _ = generate(tmp_path)
    (fresh.root / path).write_bytes(b"wrong")
    with pytest.raises(Invalid):
        fresh.write(tmp_path / "out")
    assert not (tmp_path / "out").exists()


def test_unique_replacement_scans_escaped_literals(tmp_path):
    from redexter.rsmali.discovery import unique_plan
    source = tmp_path / "input"
    source.mkdir()
    template = (Path(__file__).parents[2] / "benchmarks/phase3/Label.smali").read_bytes()
    (source / "Label.smali").write_bytes(template.replace(b"Ready", b"Re\\u0061dy"))
    (source / "Other.smali").write_bytes(template.replace(b"Lsample/Label;", b"Lsample/Other;").replace(b"Ready", b"Other"))
    fresh = tree.Tree.generate(source, tmp_path / "project", stats=Counter(), profile={})
    assert unique_plan(fresh, "Ready", "Next")["edits"][0]["file"] == "Label.smali"
    with pytest.raises(Invalid, match="0 matching"):
        unique_plan(fresh, "missing", "Next")
    with pytest.raises(Invalid, match="must change"):
        unique_plan(fresh, "Ready", "Ready")
