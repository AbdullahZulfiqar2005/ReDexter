import json
from pathlib import Path

import pytest

from redexter.rsmali.cli import main
from redexter.rsmali.discovery import discover, reviewed_plan
from redexter.rsmali.model import Invalid
from redexter.rsmali.experiment import run_experiment
from redexter.rsmali.audit import audit

ROOT = Path(__file__).resolve().parents[2]
DATA = (ROOT / "benchmarks/phase3/Label.smali").read_bytes()
METHOD = "Lsample/Label;->matches(Ljava/lang/Object;)Z"


@pytest.fixture
def source(tmp_path):
    root = tmp_path / "source"
    (root / "smali").mkdir(parents=True)
    (root / "smali/Label.smali").write_bytes(DATA)
    return root


def test_review_and_export(source, tmp_path, capsys):
    name = "smali/Label.smali"
    args = [str(source), "--literal", "Ready", "--method", METHOD.replace("matches", "old")]
    assert main(["discover", *args]) == 0
    report = json.loads(capsys.readouterr().out)
    site, = report["candidates"]
    assert not report["requested_method_partitions"] and site["scope"] == "same_class"
    assert site["source_line"] == 7 and site["method"] == METHOD
    assert "check-cast" in str(site["context"])
    assert main(["plan-string", *args, "--reviewed", site["id"], "--to", "Go"]) == 0
    plan = tmp_path / "plan.json"
    plan.write_text(capsys.readouterr().out)
    assert json.loads(plan.read_bytes()) == json.loads((ROOT / "benchmarks/phase10/plan.json").read_bytes())
    assert (source / name).read_bytes() == DATA
    out = tmp_path / "evidence"
    run_experiment(source, plan, out)
    assert (out / "control" / name).read_bytes() == DATA
    assert (out / "edited" / name).read_bytes() == DATA.replace(b"Ready", b"Go")
    assert audit(out, source, plan)["token_edits"] == 1


def test_partition_and_scope(source):
    folder = source / "smali_classes2"
    folder.mkdir()
    (folder / "Label.smali").write_bytes(DATA)
    (folder / "Other.smali").write_bytes(DATA.replace(b"Label", b"Other"))
    report = discover(source, "Ready", METHOD, folder.name, limit=1)
    assert report["total"] == 3 and report["truncated"]
    first, = report["candidates"]
    assert first["partition"] == folder.name and first["scope"] == "exact_method"
    full = discover(source, "Ready", METHOD, folder.name)
    assert full["candidates"][2]["scope"] == "other_class"
    assert len({s["id"] for s in full["candidates"]}) == 3
    plan = reviewed_plan(source, "Ready", first["id"], "Go")
    assert plan["edits"][0]["file"] == "smali_classes2/Label.smali"


def test_stale_and_missing(source):
    site, = discover(source, "Ready")["candidates"]
    assert discover(source, "keep")["total"] == 0
    assert discover(source, "rea")["total"] == 0
    for replacement in ("Ready", "\0", "\ud800"):
        with pytest.raises(Invalid):
            reviewed_plan(source, "Ready", site["id"], replacement)
    (source / "extra.txt").write_text("changed")
    with pytest.raises(Invalid, match="stale"):
        reviewed_plan(source, "Ready", site["id"], "Go")


def test_repeated_decoded_values(source):
    path = source / "smali/Label.smali"
    path.write_bytes(DATA.replace(b"    check-cast", b'    const-string/jumbo v0, "Re\\u0061dy"\n    check-cast'))
    report = discover(source, "Ready")
    assert report["total"] == 2
    for site in report["candidates"]:
        assert site["occurrences"] == 2
        with pytest.raises(Invalid, match="duplicate"):
            reviewed_plan(source, "Ready", site["id"], "Go")


def test_read_only_and_empty(source):
    path = source / "smali/Label.smali"
    path.write_bytes(DATA.replace(b"Ready", b"").replace(b".locals 1", b".unknown"))
    site, = discover(source, "")["candidates"]
    assert site["blocked"] and site["view_line"] is None
    with pytest.raises(Invalid, match="no mapped"):
        reviewed_plan(source, "", site["id"], "Go")


@pytest.mark.parametrize("limit", [0, -1, 1001])
def test_bounds(source, limit):
    with pytest.raises(Invalid):
        discover(source, "Ready", limit=limit)


def test_untrusted_tree(source):
    (source / "alias").symlink_to(source / "smali")
    with pytest.raises(Invalid):
        discover(source, "Ready")


def test_collision_and_invalid_escapes(source):
    path = source / "smali/Label.smali"
    path.write_bytes(DATA.replace(b"    check-cast", b'    const-string v0, "Next"\n    check-cast'))
    candidate, = discover(source, "Ready")["candidates"]
    with pytest.raises(Invalid):
        reviewed_plan(source, "Ready", candidate["id"], "Next")
    path.write_bytes(DATA.replace(b"Ready", b"\\q"))
    assert discover(source, r"\q")["total"] == 0


def test_multilingual_context_crlf_and_quote(source):
    path = source / "smali/Label.smali"
    path.write_bytes(DATA.replace(b"Ready", 'چائے #1'.encode()).replace(
        b'    const-string', b'    .line 15\n    # comment\n    const-string').replace(b'\n', b'\r\n'))
    report = discover(source, 'چائے #1')
    site, = report["candidates"]
    assert site["source_line"] == 9
    assert any("check-cast" in c["text"] for c in site["context"])
    plan = reviewed_plan(source, 'چائے #1', site["id"], 'New "label"')
    assert r'New \"label\"' in plan["edits"][0]["after"]


def test_minimum_limit_does_not_hide_duplicates(source):
    path = source / "smali/Label.smali"
    path.write_bytes(DATA.replace(b"    check-cast", b'    const-string v0, "Ready"\n    check-cast'))
    report = discover(source, "Ready", limit=1)
    site, = report["candidates"]
    assert report["truncated"] and report["total"] == site["occurrences"] == 2
    with pytest.raises(Invalid):
        reviewed_plan(source, "Ready", site["id"], "Go")
