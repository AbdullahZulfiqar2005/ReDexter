"""Offline tests using synthetic ZIPs, existing fixture text and a fake tool boundary."""
import json
from pathlib import Path
import shutil
import zipfile

import pytest

from benchmarks.colab import device
from benchmarks.colab.inputs import Blocked, digest, inspect_zip, manifest, partition, repack
from benchmarks.colab.runner import enroll, run_app, summarize
from benchmarks.colab.translation import coverage, export
from redexter.rsmali.tree import Tree, create_tree

ROOT = Path(__file__).resolve().parents[1]
SPEC = ROOT / "benchmarks/colab/owned.json"


def test_enrollment():
    specs = manifest(SPEC)
    totals = summarize(enroll(specs))
    assert totals["enrolled"] == 2 and totals["requested_edits"] == 4
    assert totals["negative_controls"] == 1 and totals["edited_behavior"] == 0


@pytest.mark.parametrize("key,value", [
    ("id", "../other"), ("package", "demo bad"), ("activity", ";bad"),
    ("apk", "../private.apk"), ("authorization", ""), ("sha256", "abc"),
    ("baseline", []), ("steps", ["tap"]), ("steps", ["launch", "launch"])])
def test_reject_manifest(tmp_path, key, value):
    spec = manifest(SPEC)
    spec["apps"][0][key] = value
    path = tmp_path / "bad.json"
    path.write_text(json.dumps(spec))
    with pytest.raises(ValueError):
        manifest(path)


def test_zip_inventory_and_repack(tmp_path):
    apk = tmp_path / "fixture.apk"
    with zipfile.ZipFile(apk, "w") as z:
        for name in ("classes.dex", "classes2.dex", "AndroidManifest.xml",
                     "resources.arsc", "META-INF/library.version", "META-INF/TEST.RSA"):
            z.writestr(name, name.encode())
    before, payload = inspect_zip(apk)
    assert len(before) == 2 and "META-INF/library.version" in payload
    change = tmp_path / "new.dex"
    change.write_bytes(b"new")
    out = tmp_path / "out.apk"
    repack(apk, {"classes2.dex": change}, out)
    after, actual = inspect_zip(out)
    assert actual == payload and after == {**before, "classes2.dex": digest(change)}
    with zipfile.ZipFile(out) as z:
        assert "META-INF/TEST.RSA" not in z.namelist()
    assert partition("classes10.dex") == "smali_classes10"


@pytest.mark.parametrize("name", ["classes1.dex", "classes3.dex", "../note"])
def test_invalid_input(tmp_path, name):
    archive = tmp_path / "bad.apk"
    with zipfile.ZipFile(archive, "w") as z:
        for entry in ("classes.dex", "AndroidManifest.xml", name):
            z.writestr(entry, b"data")
    with pytest.raises(Blocked):
        inspect_zip(archive)


def test_independent_partition_edits(tmp_path):
    app = manifest(SPEC)["apps"][0]
    src = tmp_path / "source"
    for part in ("smali", "smali_classes2"):
        shutil.copytree(ROOT / "fixtures/FieldTrip/smali", src / part)
    create_tree(src, tmp_path / "project")
    tree = Tree(tmp_path / "project")
    report = coverage(tree)
    # Two base constructors per partition are now readable, with no writable operands.
    assert (report["methods"], report["readable"], report["editable"]) == (16, 14, 8)
    edit = dict(app["edits"]["points"], dex="classes2.dex")
    with pytest.raises(Blocked):
        export(src, tree, tmp_path / "bad", dict(edit, to=200))
    for name in ("points", "title"):
        record = export(src, tree, tmp_path / name, edit if name == "points" else app["edits"][name])
        assert record["token_edits"] == 1
        assert record["change"]["file"].startswith("smali_classes2/" if name == "points" else "smali/")
    assert export(src, tree, tmp_path / "control") == {"token_edits": 0}


def test_ui_negative():
    xml = """<hierarchy><node package="p" text="Add" clickable="true" bounds="[10,0][40,10]"/>
        <node package="x" text="ignore"/><node package="p" text="wrong"/></hierarchy>"""
    values, point = device.observe(xml, "p", "Add")
    assert values == {"wrong", "Add"} and point == (25, 5)
    assert device.verdict([values], [["wrong"]], [["expected"]])
    assert not device.verdict([values], [["wrong"]], [["Add"]])
    assert not device.verdict([], [["wrong"]], [["expected"]])


class StandIn:
    def inspect(self, apk, app):
        return {"dex": {"classes.dex": "fixture"}, "payload": {}}

    def decode(self, apk, meta, dest):
        if apk.name == "trip.apk":
            src = ROOT / "fixtures/FieldTrip/smali"
        else:
            src = self.compiled[apk.parent]
        shutil.copytree(src, dest / "smali")

    def assemble(self, src, meta, work):
        self.compiled[work] = src / "smali"
        return {"classes.dex": work / "dummy"}

    def package(self, apk, meta, paths, work, stage):
        stage("sign")
        stage("payload")
        return work / "dummy.apk", {"dex": {"classes.dex": "fixture"}}


def test_stages_without_emulator(tmp_path):
    spec = manifest(SPEC)
    app = spec["apps"][0]
    report = {"apps": enroll({"apps": [app]})}
    fake = StandIn()
    fake.compiled = {}
    run_app(fake, None, "no KVM", app, tmp_path, tmp_path, report)
    assert report["counts"]["edited_builds"] == 2
    assert report["counts"]["exact_noop_text"] == 1
    assert report["counts"]["edited_behavior"] == 0
    for row in report["apps"]["trip"]["variants"].values():
        assert row["status"] == "build_only" and row["device"] == "blocked"
    with zipfile.ZipFile(tmp_path / "reports.zip") as z:
        assert set(z.namelist()) == {"report.json", "summary.csv"}
        assert json.loads(z.read("report.json")) == report


def test_redecode_failure_does_not_erase_other_results(tmp_path):
    class Drift(StandIn):
        def decode(self, apk, meta, dest):
            super().decode(apk, meta, dest)
            if apk.parent.name == "title":
                (dest / "smali/demo/Trip.smali").write_bytes(b"unexpected")

    fake = Drift()
    fake.compiled = {}
    app = manifest(SPEC)["apps"][0]
    report = {"apps": enroll({"apps": [app]})}
    run_app(fake, None, "no KVM", app, tmp_path, tmp_path, report)
    rows = report["apps"]["trip"]["variants"]
    assert rows["title"]["redecode"] == "failed"
    assert rows["points"]["redecode"] == "passed"
    assert report["counts"]["edited_builds"] == 1


def test_no_false_success_with_failed_original():
    app = manifest(SPEC)["apps"][1]
    info = enroll({"apps": [app]})
    variants = info["fare"]["variants"]
    for row in variants.values():
        row.update(status="passed", redecode="passed")
    variants["fee"].update(status="blocked", edit="blocked", redecode="not_run")
    counts = summarize(info)
    assert counts["requested_edits"] == 2
    assert counts["edited_behavior"] == counts["blocked_edits"] == counts["negatives_rejected"] == 1
    variants["original"]["status"] = "failed"
    assert summarize(info)["edited_behavior"] == 0
