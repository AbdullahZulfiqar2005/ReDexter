import hashlib
import io
import json
import zipfile

import pytest

from benchmarks.colab.inputs import digest, manifest
from benchmarks.phase2 import run
from scripts.prepare_phase2 import ROOT, PROTOCOL


def test_protocol_and_prior_cohorts():
    path = ROOT / PROTOCOL
    assert digest(path) == "682044495859ffc070e44507d5034a7148381d935f3d4e417626bd3b606ffc5e"
    spec = manifest(path)
    apps = spec["apps"]
    prior = json.loads((ROOT / "manifests/transfer_6.json").read_bytes())
    development = json.loads((ROOT / "manifests/development_25.json").read_bytes())
    assert prior["index_sha256"] == spec["index_sha256"]
    for field in ("family", "sha256", "package", "apk"):
        assert len({app[field] for app in apps}) == len(apps) == 5
    assert not {a["sha256"] for a in apps}.intersection(
        a["sha256"] for a in development + prior["apps"])
    excluded = prior["excluded_prefixes"] + [
        ".".join(a["package"].split(".")[:2]) for a in prior["apps"]]
    for app in apps:
        assert not any(app["package"].startswith(p + ".") for p in excluded)
        assert app["scenario"] and app["apk"] == f'{app["package"]}_{app["code"]}.apk'
        assert [k for k, v in app["edits"].items() if "negative_for" not in v] == ["request"]
    assert sum(len(a["edits"]) for a in apps) == 6


def sample():
    return dict(id="a", apk="sample.apk", size=3, sha256=hashlib.sha256(b"abc").hexdigest())


def test_fetch_checks_size_and_digest(tmp_path, monkeypatch):
    responses = iter([b"abcd", b"xyz", b"abc"])
    monkeypatch.setattr(run, "urlopen", lambda *a, **kw: io.BytesIO(next(responses)))
    assert run.acquire(sample(), tmp_path) == run.MIRRORS[2]
    assert (tmp_path / "sample.apk").read_bytes() == b"abc"


def test_missing_download(tmp_path, monkeypatch):
    monkeypatch.setattr(run, "urlopen", lambda *a, **kw: io.BytesIO(b"xyz"))
    assert run.acquire(sample(), tmp_path) is None
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize("changed", [True, False])
def test_bundle_includes_only_verified_files(tmp_path, changed):
    dest = tmp_path / "results"
    work = dest / "a/package"
    work.mkdir(parents=True)
    app = sample()
    (tmp_path / app["apk"]).write_bytes(b"abc")
    (work / "test.apk").write_bytes(b"xxx" if changed else b"abc")
    (work / "ignore.key").write_bytes(b"ignored")
    variants = dict(original={}, package={"apk_sha256": app["sha256"]}, request={})
    (dest / "report.json").write_text(json.dumps(dict(apps=dict(a=dict(variants=variants)))))
    (dest / "reports.zip").write_bytes(b"reports")
    if changed:
        with pytest.raises(ValueError, match="artifact mismatch"):
            run.preserve(tmp_path, [app], {})
    else:
        run.preserve(tmp_path, [app], {})
        with zipfile.ZipFile(tmp_path / "private.zip") as bundle:
            assert set(bundle.namelist()) == {"reports.zip", "sources.json",
                                              "a/original.apk", "a/package.apk"}


def test_diagnose_fields(tmp_path):
    from benchmarks.phase2.diagnose import compare

    first, second = tmp_path / "one", tmp_path / "two"
    first.mkdir()
    second.mkdir()
    before = ".field static a:I\n.field static b:I\n"
    (first / "X.smali").write_text(before)
    dest = second / "X.smali"
    dest.write_text("".join(reversed(before.splitlines(True))))
    diff = compare(first, second)
    assert diff["files"] == 1 and "changed_field_multisets" not in diff
    dest.write_text(before.replace("a:I", "a:I = 0x0"))
    assert compare(first, second)["implicit_to_zero"] == 1


def test_frozen_pilot_results():
    from benchmarks.colab.runner import summarize
    from scripts.prepare_phase2 import FREEZE

    spec = manifest(ROOT / PROTOCOL)
    evidence = json.loads((ROOT / "benchmarks/phase2/results.json").read_bytes())
    assert evidence["revision"] == FREEZE
    assert evidence["manifest_sha256"] == digest(ROOT / PROTOCOL)
    apps = evidence["apps"]
    assert apps.keys() == {a["id"] for a in spec["apps"]}
    for app in spec["apps"]:
        record = apps[app["id"]]
        assert record["dex"]["noop"] == record["dex"]["smali"]
        assert record["dex"]["original"] == record["dex"]["package"]
        for key, edit in app["edits"].items():
            if "negative_for" in edit:
                assert record["arms"][key]["negative_for"] == edit["negative_for"]
            assert record["arms"][key]["status"] == "blocked"
            assert record["arms"][key]["stage"] == "edit"
            assert record["arms"][key]["edit"] == "blocked"
    assert summarize({k: {"variants": v["arms"]} for k, v in apps.items()}) == evidence["counts"]
