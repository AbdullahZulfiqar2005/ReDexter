import json
from pathlib import Path

import pytest

from redexter.rsmali.cli import main
from redexter.rsmali.experiment import run_experiment
from redexter.rsmali.model import Invalid
from redexter.rsmali.observations import evaluate

ROOT = Path(__file__).resolve().parents[2]
FIX = ROOT / "fixtures/rsmali"
PLAN = ROOT / "examples/rsmali/counter.json"


def test_expected_outputs_and_negative_control(tmp_path, capsys):
    run = tmp_path / "good"
    run_experiment(FIX, PLAN, run)
    assert main(["observe-counter", str(run)]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["passed"] and len(report["checks"]) == 36
    assert [r["observed"] for r in report["checks"] if "tap" in r] == [1, 2, 2, 4]
    wrong = tmp_path / "wrong.json"
    wrong.write_bytes(PLAN.read_bytes().replace(b"count + 2", b"count + 3"))
    run = tmp_path / "bad"
    # Intentional negative control passes all text checks but fails the desired task.
    assert run_experiment(FIX, wrong, run)["edited"] == "verified"
    assert main(["observe-counter", str(run)]) == 1
    report = json.loads(capsys.readouterr().out)
    assert not report["passed"]
    failures = [r for r in report["checks"] if not r["passed"]]
    assert len(failures) == 5 and all(r["variant"] == "edited" for r in failures)
    assert failures[-1]["observed"] == 6


def test_bounded_execution():
    source = (FIX / "Score.smali").read_bytes()
    with pytest.raises(Invalid, match="exceeded"):
        evaluate(source.replace(b"-0x1", b"0x0"), "sumDown(I)I", (1,), limit=30)
    with pytest.raises(Invalid, match="unsupported"):
        evaluate(source.replace(b"mul-int/lit8", b"unknown"), "twice(I)I", (1,))
    with pytest.raises(Invalid, match="count"):
        evaluate(source, "twice(I)I", (1, 2))


def test_signed_distance_and_loop():
    counter = (FIX / "Counter.smali").read_bytes()
    score = (FIX / "Score.smali").read_bytes()
    for a in range(-10, 11):
        for b in range(-10, 11):
            assert evaluate(counter, "distance(II)I", (a, b)) == abs(a-b)
    for n in range(101):
        assert evaluate(score, "sumDown(I)I", (n,)) == n * (n+1) // 2
