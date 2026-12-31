"""Synthetic enrollment and report checks only."""
import json

import pytest

from benchmarks.colab.inputs import digest
from benchmarks.colab.runner import enroll
from benchmarks.phase8.trial import REV, rank, score, validate


@pytest.fixture
def cohort(tmp_path):
    path = tmp_path / "manifest.json"
    apps = []
    for i, package in enumerate(sorted((f"test.app{j}" for j in range(25)), key=rank)):
        request = dict(dex="classes.dex", method="Lscreen;->label()V",
                       **{"from": "Hello", "to": "Hello [R8]"}, expected=[["Hello [R8]", "Keep"]]*2)
        edits = dict(request=request)
        if not i:
            edits["wrong"] = dict(request, to="Hello [W8]", negative_for="request",
                                  expected=[["Hello [W8]", "Keep"]]*2)
        apps.append(dict(id=f"a{i}", package=package, family=f"test{i}",
                         apk=f"test{i}.apk", sha256=f"{i+123:064x}", version="1",
                         source="synthetic", authorization="test", abi=["any"],
                         min_sdk=21, code=1, dex_files=["classes.dex"], scenario="Greeting",
                         activity=".Main", steps=["launch", "restart"],
                         baseline=[["Hello", "Keep"]]*2, edits=edits))
    spec = dict(schema=1, compiler=REV, index_sha256="a"*64, apps=apps)
    path.write_text(json.dumps(spec))
    return path, spec


@pytest.mark.parametrize("key,value", [
    ("package", "org.debian.eugen.headingcalculator"), ("family", "TEST1"),
    ("package", "com.darkempire78.opencalculator"), ("sha256", f"{124:064x}"),
    ("apk", "test1.apk"), ("steps", []),
])
def test_reject_overlap_or_missing_actions(cohort, key, value):
    path, spec = cohort
    spec["apps"][0][key] = value
    path.write_text(json.dumps(spec))
    with pytest.raises(ValueError):
        validate(path)


def test_control_and_review(cohort):
    path, spec = cohort
    edits = spec["apps"][0]["edits"]
    edits["request"]["review"] = {}
    path.write_text(json.dumps(spec))
    with pytest.raises(ValueError, match="unreviewed"):
        validate(path)
    del edits["request"]["review"]
    edits["wrong"]["to"] = "Hello [R8]"
    path.write_text(json.dumps(spec))
    with pytest.raises(ValueError, match="wrong control"):
        validate(path)


def test_build_checkpoint(cohort):
    path, spec = cohort
    pin = digest(path)
    report = dict(status="running", revision=REV, manifest_sha256=pin, apps=enroll(spec))
    result = score(path, report, pin)
    assert result["enrolled"] == 25 and not any(result["counts"].values())
    variants = report["apps"]["a0"]["variants"]
    variants["original"]["inspect"] = "passed"
    for name in ("package", "smali", "noop", "request", "wrong"):
        variants[name].update(dict.fromkeys(
            ("package", "assembly", "sign", "payload", "redecode", "export", "edit"), "passed"),
            apk_sha256="b"*64, token_edits=int(name != "noop"))
    result = score(path, report, pin)
    assert all(v == 1 for v in result["counts"].values())
    assert result["runtime"] == "unscored"
    variants["smali"]["redecode"] = "failed"
    counts = score(path, report, pin)["counts"]
    assert counts["request_strict"] == 1 and counts["all_controls_and_request_strict"] == 0
    variants["request"]["redecode"] = "failed"
    counts = score(path, report, pin)["counts"]
    assert counts["request_strict"] == 0 and counts["request_signed_payload"] == 1
    with pytest.raises(ValueError):
        score(path, report, "0"*64)
    report["apps"].pop("a1")
    with pytest.raises(ValueError):
        score(path, report, pin)


def test_order_and_replacement(cohort):
    path, spec = cohort
    apps = spec["apps"]
    apps[1], apps[2] = apps[2], apps[1]
    path.write_text(json.dumps(spec))
    with pytest.raises(ValueError, match="order"):
        validate(path)
    apps[1], apps[2] = apps[2], apps[1]
    apps[1]["edits"]["request"]["to"] = "different"
    path.write_text(json.dumps(spec))
    with pytest.raises(ValueError, match="replacement"):
        validate(path)
