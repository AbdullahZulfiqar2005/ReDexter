import json
from pathlib import Path

import pytest

from benchmarks.colab.inputs import Blocked, manifest
from benchmarks.colab.translation import export
from redexter.rsmali.cli import main
from redexter.rsmali.context import apply_context, context_plan
from redexter.rsmali.discovery import discover, reviewed_plan
from redexter.rsmali.model import Invalid

CALL = 'invoke-virtual {p0, v0}, Lsample/Card;->title(Ljava/lang/CharSequence;)V'
SOURCE = ('''.class public Lsample/Card;
.super Ljava/lang/Object;
.method public show()V
    .locals 1
    const-string v0, ""
    invoke-virtual {p0, v0}, Lsample/Card;->subtitle(Ljava/lang/String;)V
    const-string v0, "" # retain
    .line 8
    ''' + CALL + '''
    return-void
.end method
''').replace('\n', '\r\n').encode()


@pytest.fixture
def source(tmp_path):
    root = tmp_path / "input"
    (root / "smali").mkdir(parents=True)
    (root / "smali/Card.smali").write_bytes(SOURCE)
    (root / "other").write_bytes(b"unchanged")
    return root


def chosen(root):
    return discover(root, "")["candidates"][1]["id"]


@pytest.mark.parametrize("value", ["Go", 'a "quote" #', "آغاز", "x\ny", "😀"])
def test_exact_bytes(source, tmp_path, value):
    site = chosen(source)
    with pytest.raises(Invalid, match="duplicate"):
        reviewed_plan(source, "", site, value)
    plan = context_plan(source, "", site, value)
    assert plan["review"]["argument"] == 0
    dest = tmp_path / "out"
    evidence = apply_context(source, plan, dest)
    assert evidence["token_edits"] == 1
    assert (source / "smali/Card.smali").read_bytes() == SOURCE
    assert (dest / "other").read_bytes() == b"unchanged"
    token = json.dumps(value, ensure_ascii=False).encode()
    assert (dest / "smali/Card.smali").read_bytes() == SOURCE.replace(b'"" # retain', token + b' # retain')


@pytest.mark.parametrize("bad", ["", "\0", "\ud800"])
def test_replacements(source, bad):
    with pytest.raises(Invalid):
        context_plan(source, "", chosen(source), bad)


@pytest.mark.parametrize("call", [
    CALL.replace("v0", "p0"), CALL.replace("CharSequence", "Object"),
    CALL.replace("title(Ljava/lang/CharSequence;", "subtitle(Ljava/lang/String;"),
    ":jump\n    " + CALL, "move-object v0, p0\n    " + CALL,
    CALL.replace("v0", "v0, v0"), ".catchall invalid\n    " + CALL])
def test_reject_ambiguous_or_indirect(source, call):
    (source / "smali/Card.smali").write_bytes(SOURCE.replace(CALL.encode(), call.encode()))
    with pytest.raises(Invalid):
        context_plan(source, "", chosen(source), "Go")


@pytest.mark.parametrize("field", ["source_sha256", "context_sha256", "partition", "consumer",
                                    "source_line", "id", "argument"])
def test_tampered(source, tmp_path, field):
    plan = context_plan(source, "", chosen(source), "Go")
    plan["review"][field] = "wrong"
    with pytest.raises(Invalid):
        apply_context(source, plan, tmp_path / "out")
    assert not (tmp_path / "out").exists()


def test_stale_and_wrong_dex(source, tmp_path):
    plan = context_plan(source, "", chosen(source), "Go")
    with pytest.raises(Blocked):
        export(source, None, tmp_path / "bad", dict(plan, dex="classes2.dex"))
    (source / "other").write_bytes(b"drift")
    with pytest.raises(Invalid, match="stale"):
        apply_context(source, plan, tmp_path / "out")


def test_cli(source, tmp_path, capsys):
    plan = tmp_path / "plan.json"
    assert main(["plan-context", str(source), "--literal", "", "--reviewed", chosen(source),
                 "--to", "Go"]) == 0
    plan.write_text(capsys.readouterr().out)
    args = ["apply-context", str(source), "--plan", str(plan), "--out", str(tmp_path / "out")]
    assert main(args) == 0
    assert main(args) == 2


def test_protocol():
    root = Path(__file__).resolve().parents[2]
    old = {a["id"]: a for a in manifest(root / "benchmarks/phase3/protocol.json")["apps"]}
    records = manifest(root / "benchmarks/phase5/protocol.json")["apps"]
    assert [a["id"] for a in records] == ["heading", "toy", "signboard"]
    for app in records:
        original = old[app["id"]]
        assert app["sha256"] == original["sha256"]
        for key, edit in app["edits"].items():
            assert edit.pop("review")["partition"] == "smali"
            edit["method"] = app["original_method"]
            assert edit == original["edits"][key]
