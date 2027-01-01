from pathlib import Path

import pytest

from benchmarks.colab.translation import export
from benchmarks.phase9.compare import differences
from benchmarks.phase9.summarize import summarize
from redexter.rsmali.discovery import discover
from redexter.rsmali.edits import compile_view
from redexter.rsmali.model import Invalid
from redexter.rsmali.parser import parse
from redexter.rsmali.references import decode_string
from redexter.rsmali.tree import Tree, create_tree
from redexter.rsmali.view import render


SOURCE = (Path(__file__).resolve().parents[1] / "benchmarks/phase3/Label.smali").read_bytes()


@pytest.mark.parametrize("slashes", range(7))
def test_escaped_apostrophe_pairs(slashes):
    token = '"' + "\\" * slashes + "'" + '"'
    assert decode_string(token) == "\\" * (slashes // 2) + "'"
    source = SOURCE.replace(b'"Ready"', token.encode()).replace(b"\n", b"\r\n")
    doc = parse(source)
    view = render(doc)
    assert compile_view(doc, view) == (source, [])
    result, edits = compile_view(doc, view.replace(token.encode(), b'"Next"'))
    assert result == source.replace(token.encode(), b'"Next"') and len(edits) == 1


@pytest.mark.parametrize("token", [r'''"a\'\q"''', r'''"a\'\u0000"''', r'''"a\'\ud800"''', '"x\\"'])
def test_malformed_strings_still_rejected(token):
    with pytest.raises(Invalid):
        decode_string(token)


def test_duplicate_and_collision():
    source = SOURCE.replace(b"    check-cast", b"""    const-string v0, "isn\\'t"\n    check-cast""")
    doc = parse(source)
    with pytest.raises(Invalid):
        compile_view(doc, render(doc).replace(b"Ready", b"isn't"))
    duplicate = parse(source.replace(b"Ready", b"isn't"))
    with pytest.raises(Invalid):
        compile_view(duplicate, render(duplicate).replace(b"isn't", b"Next"))


@pytest.mark.parametrize("target", [True, False])
def test_full_export_and_discovery(tmp_path, target):
    root = tmp_path / "source"
    owner = Path("smali/sample/Label.smali")
    (root / owner).parent.mkdir(parents=True)
    token = b"can\\'t"
    data = SOURCE.replace(b"    check-cast", b'    const-string v0, "can\\\'t"\n    check-cast')
    (root / owner).write_bytes(data)
    create_tree(root, tmp_path / "tree")
    tree = Tree(tmp_path / "tree")
    assert export(root, tree, tmp_path / "unchanged")["token_edits"] == 0
    assert (tmp_path / "unchanged" / owner).read_bytes() == data
    assert len(discover(root, "can't")["candidates"]) == 1
    edit = {"method": parse(data).methods[0].identity, "dex": "classes.dex",
            "from": "can't" if target else "Ready", "to": "done"}
    assert export(root, tree, tmp_path / "out", edit)["token_edits"] == 1
    assert (tmp_path / "out" / owner).read_bytes() == data.replace(token if target else b"Ready", b"done")


def test_deltas(tmp_path):
    left, right = tmp_path / "a", tmp_path / "b"
    left.mkdir()
    right.mkdir()
    src = b".field static x:Z = false\n.field static y:Ljava/lang/Object; = null\n"
    (left / "a.smali").write_bytes(src)
    (right / "a.smali").write_bytes(src.replace(b" = false", b"").replace(b" = null", b""))
    delta = differences(left, right)
    assert delta == dict(files=1, removed_false=1, removed_null=1, missing=0, extra=0)
    arm = dict(dex={"classes.dex": "a"}, redecode="failed")
    original = dict(apps={"a": dict(variants=dict(smali=arm, noop=arm))}, tools={})
    row = dict(dex=arm["dex"], differences=delta)
    trial = dict(apps={"a": row}, toolchain={})
    assert summarize(original, trial)["apps"]["only_field_initializers_removed"] == 1
    (right / "a.smali").write_bytes(src.replace(b"x:Z", b"w:Z"))
    row["differences"] = differences(left, right)
    assert summarize(original, trial)["apps"]["other_differences"] == 1
    row["dex"] = {"classes.dex": "b"}
    assert summarize(original, trial)["apps"] == {"unmatched_dex": 1}
    trial["apps"].clear()
    assert summarize(original, trial)["apps"] == {"not_run": 1}


def test_launch_baseline_and_wrong_control(tmp_path):
    from benchmarks.phase9.runtime import classify, observe_arm, outcome
    app = dict(package="sample.app", activity=".Main", steps=["launch", "restart"],
               baseline=[["Stay", "Old"]]*2, edits={
                   "wrong": {"expected": [["Stay", "Wrong"]]*2},
                   "request": {"expected": [["Stay", "New"]]*2}})
    observations = [{"Stay", "Wrong"}]*2
    assert classify(app, "wrong", observations) == "matched"
    assert classify(app, "request", observations) == "mismatch"
    assert classify(app, "request", [{"Stay", "Old", "New"}]*2) == "ambiguous"
    assert classify(app, "request", [{"Stay", "New"}, {"New"}]) == "mismatch"
    assert classify(app, "request", [{"Stay", "New"}]) == "unobserved"
    records = {k: dict(ui="matched") for k in ("original", "package", "smali", "noop", "request")}
    assert outcome(records) == "matched"
    records["smali"]["ui"] = "unobserved"
    assert outcome(records) == "controls_unverified"
    records["original"]["ui"] = "mismatch"
    assert outcome(records) == "baseline_unverified"

    class FakeDevice:
        calls = []

        def adb(self, *args):
            self.calls.append(args)
            if args[0] in ("install", "uninstall"):
                return "Success"
            if "start" in args:
                return "Status: ok"
            if "cat" in args:
                return ('<hierarchy><node package="sample.app" text="Stay"/>'
                        '<node package="other" text="New"/></hierarchy>')
            return ""

    d = FakeDevice()
    row = observe_arm(d, app, "request", "sample.apk", tmp_path)
    assert row["ui"] == "mismatch" and len(row["screens"]) == 2
    assert d.calls[-1] == ("uninstall", "sample.app")
    assert sum("force-stop" in args for args in d.calls) == 2


def test_recheck_compiled_class():
    from benchmarks.phase9.verify import check_class
    edit = {"method": parse(SOURCE).methods[0].identity, "from": "Ready", "to": "It's ready"}
    changed = SOURCE.replace(b"Ready", b"It's ready")
    assert check_class(SOURCE, changed, edit) == "exact_token"
    assert check_class(SOURCE, changed.replace(b"'", b"\\'"), edit) == "escaped_apostrophe"
    with pytest.raises(ValueError, match="unexpected additional"):
        check_class(SOURCE, changed.replace(b"v0,", b"p0,"), edit)
    with pytest.raises(ValueError, match="missing or ambiguous"):
        check_class(SOURCE, SOURCE, edit)


def test_replay_class(tmp_path):
    from benchmarks.phase9.__main__ import replay_class
    edit = {"method": parse(SOURCE).methods[0].identity, "dex": "classes.dex",
            "from": "Ready", "to": "It's ready"}
    _, snippets = replay_class(SOURCE, {"edits": {"request": edit}}, tmp_path)
    assert "Ready" in snippets[0]
    assert all("It's ready" in text for text in snippets[1:])
    assert (tmp_path / "editor.html").is_file()
