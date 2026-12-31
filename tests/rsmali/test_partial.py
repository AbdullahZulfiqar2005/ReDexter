from pathlib import Path

import pytest

from benchmarks.colab.inputs import Blocked
from benchmarks.colab.translation import coverage, export
from redexter.rsmali.edits import compile_view
from redexter.rsmali.model import Invalid
from redexter.rsmali.parser import parse
from redexter.rsmali.project import Project, create
from redexter.rsmali.tree import Tree, create_tree
from redexter.rsmali.view import mapping, render

SOURCE = (Path(__file__).resolve().parents[2] / "benchmarks/phase3/Label.smali").read_bytes()


@pytest.mark.parametrize("token", [b'""', b'"#tag"', b'"a\\"b"', b'"\\u263a"', '"سلام"'.encode()])
def test_splice_only_literal(token):
    data = SOURCE.replace(b"\n", b"\r\n").replace(b"Ready", "café".encode())
    doc = parse(data)
    view = render(doc)
    assert doc.methods[0].reason and b"unique strings only" in view
    assert compile_view(doc, view) == (data, [])
    old = '"café"'.encode()
    result, patches = compile_view(doc, view.replace(old, token))
    assert len(patches) == 1 and result == data.replace(old, token)
    assert patches[0].span.start == data.index(old)
    assert len([f for line in mapping(doc)["lines"] for f in line["fields"]]) == 1


@pytest.mark.parametrize("old,new", [
    (b"Ready", b"\\q"), (b"Ready", b"\\u0000"), (b"Ready", b"\\udfff"),
    (b"Ready", b'X" # injected'), (b"v0,", b"v1,"), (b"keep", b"changed"),
    (b"check-cast", b"move-object"), (b".locals 1", b".locals 2"),
    (b"const-string", b"const-string/jumbo"), (b")Z", b")I")])
def test_reject_unmapped_bytes(old, new):
    doc = parse(SOURCE)
    with pytest.raises(Invalid):
        compile_view(doc, render(doc).replace(old, new))


@pytest.mark.parametrize("extra", [
    b'const-string/jumbo v0, "Re\\u0061dy"', b'const-string v0, "Ready"',
    b'const-string v0, "\\q"', b'const-string v2, "bad"',
    b'.annotation runtime Lx;', b'.registers 4', b'.unknown'])
def test_fail_closed(extra):
    data = SOURCE.replace(b"    check-cast", extra + b"\n    check-cast")
    doc = parse(data)
    assert compile_view(doc, render(doc)) == (data, [])
    with pytest.raises(Invalid):
        compile_view(doc, render(doc).replace(b"Ready", b"Go"))


def test_reject_collision_with_third_field_remaining():
    doc = parse(SOURCE.replace(b"    check-cast", b'const-string v0, "Go"\nconst-string v0, "X"\n    check-cast'))
    with pytest.raises(Invalid, match="ambiguous"):
        compile_view(doc, render(doc).replace(b"Ready", b"Go"))


def test_stale_and_unterminated(tmp_path):
    path = tmp_path / "Label.smali"
    path.write_bytes(SOURCE)
    create(path, tmp_path / "p")
    (tmp_path / "p/original/Label.smali").write_bytes(SOURCE + b"# changed")
    with pytest.raises(Invalid, match="stale"):
        Project.load(tmp_path / "p")
    with pytest.raises(Invalid):
        parse(SOURCE.replace(b".end method", b""))


def test_export_and_restore(tmp_path):
    root = tmp_path / "source"
    (root / "smali").mkdir(parents=True)
    name = "smali/Label.smali"
    (root / name).write_bytes(SOURCE)
    create_tree(root, tmp_path / "project")
    tree = Tree(tmp_path / "project")
    summary = coverage(tree)
    assert summary["partial"] == summary["editable"] == 1 and not summary["readable"]
    request = {"method": parse(SOURCE).methods[0].identity, "dex": "classes.dex",
               "from": "Ready", "to": "Go"}
    assert export(root, tree, tmp_path / "out", request)["token_edits"] == 1
    assert (tmp_path / "out" / name).read_bytes() == SOURCE.replace(b"Ready", b"Go")
    with pytest.raises(Blocked):
        export(root, tree, tmp_path / "bad", dict(request, method="Lsample/Label;->missing()Z"))
    export(root, tree, tmp_path / "again")
    assert (tmp_path / "again" / name).read_bytes() == SOURCE
