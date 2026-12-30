import json
from pathlib import Path

import pytest

from redexter.rsmali.cli import main
from redexter.rsmali.experiment import run_experiment
from redexter.rsmali.model import Invalid

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "fixtures/rsmali"
PLAN = ROOT / "examples/rsmali/counter.json"


def contents(root):
    return {p.relative_to(root): p.read_bytes() for p in root.rglob("*") if p.is_file()}


def test_reproducible_experiment(tmp_path):
    first, second = tmp_path / "one", tmp_path / "two"
    cmd = ["experiment", str(SOURCE), "--plan", str(PLAN), "--out", str(first)]
    assert main(cmd) == 0
    assert main(cmd) == 2
    report = run_experiment(SOURCE, PLAN, second)
    assert contents(first) == contents(second)
    assert contents(SOURCE) == contents(first / "control")
    expected = contents(SOURCE)
    name = Path("Counter.smali")
    expected[name] = expected[name].replace(b"0x1", b"0x2").replace(b"add-int ", b"sub-int ")
    assert contents(first / "edited") == expected
    assert report == json.loads((first / "evidence.json").read_bytes())
    assert len(report["changes"]) == 2 and report["device"] == "not_run"
    assert main(["verify", str(first / "project"), str(first / "edited")]) == 0


@pytest.mark.parametrize("field,value", [
    ("source_sha256", "expired"), ("before", "old"), ("method", "other"),
    ("line", True), ("line", 0), ("line", 123456789), ("file", "../Counter.smali"),
    ("after", "    result = count + 1;"), ("after", "    result = count + 200"),
    ("after", "    result = count + 3\n"), ("after", "    result = a + b"),
    ("unknown", 0)])
def test_reject_plan(tmp_path, field, value):
    data = json.loads(PLAN.read_bytes())
    data["edits"][0][field] = value
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps(data))
    with pytest.raises(Invalid):
        run_experiment(SOURCE, bad, tmp_path / "experiment")
    assert list(tmp_path.iterdir()) == [bad]


def test_duplicate_edits_and_keys(tmp_path):
    data = json.loads(PLAN.read_bytes())
    data["edits"].append(data["edits"][0])
    bad = tmp_path / "bad.json"
    for text in (json.dumps(data), '{"schema":1,"schema":2}'):
        bad.write_text(text)
        with pytest.raises(Invalid, match="duplicate"):
            run_experiment(SOURCE, bad, tmp_path / "experiment")
