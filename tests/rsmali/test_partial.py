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
    (b"Ready", b'X" # injected'), (b"local0 =", b"local1 ="), (b"arg1 as", b"arg2 as"),
    (b"as java.lang.String", b"as java.lang.Object"), (b"unique strings only", b"editable"),
    (b"local0.equals", b"local0.compare"), (b"-> bool", b"-> i32")])
def test_reject_unmapped_bytes(old, new):
    doc = parse(SOURCE)
    assert old in render(doc)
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


def test_direct_comparison_independent_of_maps():
    from benchmarks.phase3.compare import one_literal
    request = {"method": "Lsample/Label;->matches(Ljava/lang/Object;)Z",
               "from": "Ready", "to": "Go"}
    direct = SOURCE.replace(b" # keep", b"")
    edited = direct.replace(b"Ready", b"Go")
    assert one_literal(direct, edited, request)
    assert not one_literal(direct, edited + b"\n", request)
    assert not one_literal(direct, direct, request)
    assert not one_literal(direct, edited, dict(request, method="Lsample/Label;->other()V"))


@pytest.mark.parametrize("register,ok", [("v255", True), ("v256", False), ("p0", False)])
def test_jumbo_register_boundary(register, ok):
    data = SOURCE.replace(b".locals 1", b".registers 257").replace(
        b"const-string v0", b"const-string/jumbo " + register.encode())
    doc = parse(data)
    view = render(doc)
    assert compile_view(doc, view) == (data, [])
    if ok:
        result, _ = compile_view(doc, view.replace(b"Ready", b"Next"))
        assert result == data.replace(b"Ready", b"Next")
    else:
        with pytest.raises(Invalid):
            compile_view(doc, view.replace(b"Ready", b"Next"))


def test_cast_alone_stays_opaque():
    data = SOURCE.replace(b")Z\n    .locals", b")I\n    .locals")
    doc = parse(data)
    assert "check-cast" in doc.methods[0].reason
    view = render(doc)
    assert compile_view(doc, view.replace(b"Ready", b"Next"))[0] == data.replace(b"Ready", b"Next")


def test_browser_and_preview_share_only_mapped_fields(tmp_path):
    from redexter.rsmali.editor import _entry
    from redexter.rsmali.preview import comparison
    path = tmp_path / "Label.smali"
    path.write_bytes(SOURCE)
    view = create(path, tmp_path / "p")
    view.write_bytes(view.read_bytes().replace(b"Ready", b"Go"))
    project = Project.load(tmp_path / "p")
    fields = [p for row in _entry(project)["lines"] for p in row["parts"] if isinstance(p, dict)]
    assert [p["value"] for p in fields] == ['"Go"']
    html = comparison(project.doc, parse(project.compile()[0]))
    assert "<mark>&quot;Go&quot;</mark>" in html


def test_phase3_protocol():
    from benchmarks.colab.inputs import manifest
    from scripts.phase3 import ROOT, PROTOCOL
    old = manifest(ROOT / "benchmarks/phase2/protocol.json")
    new = manifest(ROOT / PROTOCOL)
    assert new["apps"][:-1] == old["apps"]
    assert new["apps"][-1]["id"] == "signboard"
    for field in ("sha256", "package", "family"):
        assert len({a[field] for a in new["apps"]}) == 6


def test_partial_experiment_and_audit(tmp_path):
    from redexter.rsmali.audit import audit
    from redexter.rsmali.experiment import run_experiment
    root = tmp_path / "fixture"
    (root / "smali").mkdir(parents=True)
    (root / "smali/Label.smali").write_bytes(SOURCE)
    plan = Path(__file__).resolve().parents[2] / "benchmarks/phase10/plan.json"
    bundle = tmp_path / "evidence"
    run_experiment(root, plan, bundle)
    assert audit(bundle, root, plan)["token_edits"] == 1
    exported = bundle / "edited/smali/Label.smali"
    assert exported.read_bytes() == SOURCE.replace(b"Ready", b"Go")
    exported.write_bytes(exported.read_bytes().replace(b"keep", b"edited"))
    with pytest.raises(Invalid):
        audit(bundle, root, plan)
