"""Fast checks for the benchmark apparatus, never an Android substitute."""
import json
from pathlib import Path

import pytest

from benchmarks.adapter import Blocked, translate
from benchmarks.device import CONFIG, compare, screen
from benchmarks.verify import verify
from redexter.rsmali.model import Invalid

SAMPLE = b""".class public Lbench/fare/FareActivity;
.super Ljava/lang/Object;
.method private static ticket()I
    .registers 1
    const/4 v0, 0x3
    return v0
.end method
.method private static dockFee()J
    .registers 2
    const-wide/16 v0, 0x2
    return-wide v0
.end method
"""


def fixture(tmp_path, data=SAMPLE):
    source = tmp_path / "in"
    source.mkdir()
    (source / "FareActivity.smali").write_bytes(data)
    return source


@pytest.mark.parametrize("arm", ["noop", "ticket", "negative"])
def test_opaque_preservation(tmp_path, arm):
    record = {}
    request = CONFIG["negative"] if arm == "negative" else CONFIG["edits"].get(arm)
    translate(fixture(tmp_path), tmp_path / "project", tmp_path / "out", record,
              CONFIG["owner"], request)
    expected = SAMPLE.replace(b"0x3", hex(request["to"]).encode()) if request else SAMPLE
    assert (tmp_path / "out/FareActivity.smali").read_bytes() == expected
    assert record["methods"] == 2 and record["readable"] == 1
    assert record["token_edits"] == int(bool(request))


def test_opaque_is_not_editable(tmp_path):
    with pytest.raises(Blocked, match="unsupported"):
        translate(fixture(tmp_path), tmp_path / "project", tmp_path / "out", {},
                  CONFIG["owner"], CONFIG["edits"]["fee"])
    assert not (tmp_path / "out").exists()


def test_malformed_method_blocks_import(tmp_path):
    with pytest.raises(Invalid, match="unterminated"):
        translate(fixture(tmp_path, SAMPLE.rstrip().removesuffix(b".end method")),
                  tmp_path / "project", tmp_path / "out", {}, CONFIG["owner"])


def test_ambiguous_is_blocked(tmp_path):
    data = SAMPLE.replace(b"    return v0", b"    const/4 v0, 0x3\n    return v0")
    with pytest.raises(Blocked, match="found 2"):
        translate(fixture(tmp_path, data), tmp_path / "project", tmp_path / "out",
                  {}, CONFIG["owner"], CONFIG["edits"]["ticket"])


def test_ui_extraction():
    xml = """<hierarchy>
    <node package="bench.fare" text="River Ferry"/>
    <node package="other" text="Total 18 credits"/>
    <node package="bench.fare" text="Total 12 credits"/>
    <node package="bench.fare" text="Add passenger" clickable="true" bounds="[4,6][10,14]"/>
    </hierarchy>"""
    assert screen(xml) == (12, (7, 10))
    for word in ("River Ferry", "Total 12", "Add passenger"):
        with pytest.raises(ValueError):
            screen(xml.replace(word, "Unexpected"))


def test_wrong_behavior_and_restart():
    assert compare("ticket", [2, 7, 12, 12])["passed"]
    assert not compare("ticket", [2, 7, 12, 2])["passed"]
    assert not compare("ticket", [2, 6, 10, 10])["passed"]
    assert compare("negative", [2, 6, 10, 10])["passed"]
    assert not compare("negative", [2, 7, 12, 12])["passed"]
    assert not compare("negative", [])["passed"]


def test_missing_measurement(tmp_path):
    for name in ("build", "device"):
        (tmp_path / f"{name}.json").write_text(json.dumps({}))
    with pytest.raises(ValueError, match="missing"):
        verify(tmp_path)


def test_predeclared_oracle_arithmetic():
    # Derive each expected UI state from the number of passengers independently.
    counts = (0, 1, 2, 2)
    price = CONFIG["edits"]["ticket"]
    fee = CONFIG["edits"]["fee"]
    assert CONFIG["baseline"] == [fee["from"] + price["from"] * n for n in counts]
    assert price["expected"] == [fee["from"] + price["to"] * n for n in counts]
    assert fee["expected"] == [fee["to"] + price["from"] * n for n in counts]
    assert CONFIG["negative"]["actual_control"] == [
        fee["from"] + CONFIG["negative"]["to"] * n for n in counts
    ]


def test_misleading_launch_only():
    # The original and intended ticket variant have identical initial screens.
    assert CONFIG["baseline"][0] == CONFIG["edits"]["ticket"]["expected"][0]
    assert not compare("ticket", CONFIG["baseline"])["passed"]
    assert not compare("ticket", CONFIG["baseline"][:1])["passed"]
