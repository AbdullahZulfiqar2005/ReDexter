"""Synthetic UI data tests the replay logic. These are not device observations."""
import base64
import hashlib
import json
from copy import deepcopy

import pytest

from benchmarks.phase6.prepare import cases
from benchmarks.phase6.run import frames
from benchmarks.phase7.replay import ORDER, STEPS, replay, verify


def record(case):
    app, arm = case["app"], case["arm"]
    edit = arm == "request"
    value = "10:00 min" if edit else "10:00"
    editor = "android.widget.EditText"
    label = "Draft" if edit else ""
    fields = {
        "heading": [{"course": "TC", "result": "x0" if arm == "wrong" else "[0]" if edit else "0"}]*2,
        "chess": [{"t_Player1": value, "t_Player2": value}]*3,
        "toy": [{"display": s} for s in ("12", "Bye" if edit else "", "")],
        "page": [{editor: s} for s in ("abc", label, label+"z")],
        "signboard": [{"button1": "APPLY" if edit else "OK", "button2": "Cancel", editor: s}
                      for s in ("original", "trial")],
        "timer": [{"scramble": "Begin inspection!"}] + [
            {"timer": "00:00:" + t, "scramble": "Solve!" if edit else "Go!"}
            for t in ("100", "200", "300", "300")],
    }
    screens = []
    for i, (step, widgets) in enumerate(zip(STEPS[app], fields[app], strict=True)):
        screens.append(dict(step=step, ms=i*1300, views=[{
            "package": case["package"], "id": k, "class": k, "text": v} for k,v in widgets.items()]))
    return dict(status="completed", case=case, frames=screens, reset=True, stage="finished")


@pytest.fixture
def evidence():
    return dict(schema=1, device="synthetic", observer="1"*64, runner="2"*64, status="finished",
                records=[record(c) for c in sorted(cases(), key=lambda r: ORDER.index(r["arm"]))])


def arm(data, name, key):
    return next(v for v in data["records"] if v["case"]["app"] == name and v["case"]["arm"] == key)


def test_all(evidence):
    result = replay(evidence)
    assert result["counts"] == {"passed": 31} and len(result["behavior"]) == 6
    assert len(result["strict_and_behavior"]) == 5 and "timer" not in result["strict_and_behavior"]
    assert result["wrong_rejected"]


@pytest.mark.parametrize("name", STEPS)
def test_noop_cannot_substitute(evidence, name):
    arm(evidence, name, "request")["frames"] = arm(evidence, name, "noop")["frames"]
    assert name not in replay(evidence)["behavior"]


@pytest.mark.parametrize("key", ["original", "smali", "noop", "package", "request"])
def test_missing_control(evidence, key):
    arm(evidence, "toy", key).update(status="blocked", frames=[])
    assert "toy" not in replay(evidence)["behavior"]


def test_wrong_and_clock(evidence):
    arm(evidence, "heading", "wrong")["frames"] = arm(evidence, "heading", "request")["frames"]
    arm(evidence, "chess", "request")["frames"][0]["views"].pop()
    result = replay(evidence)
    assert not result["wrong_rejected"] and "chess" not in result["behavior"]


def test_motion(evidence):
    arm(evidence, "timer", "original")["frames"][-1]["views"][0]["text"] = "00:01:400"
    assert "timer" not in replay(evidence)["behavior"]


@pytest.mark.parametrize("mode", ["foreign", "swap", "hash", "missing", "duplicate", "time", "reset"])
def test_malformed(evidence, mode):
    rows = evidence["records"]
    first = rows[0]
    if mode == "foreign":
        first["frames"][0]["views"][0]["package"] = "foreign"
    elif mode == "swap":
        first["frames"].reverse()
    elif mode == "hash":
        first["case"]["sha256"] = "0"*64
    elif mode == "missing":
        rows.pop()
    elif mode == "duplicate":
        rows[1] = deepcopy(first)
    elif mode == "time":
        first["frames"][1]["ms"] = 0
    else:
        first["reset"] = False
    with pytest.raises(ValueError):
        replay(evidence)


def test_checkpoint(evidence):
    evidence.update(status="running", records=evidence["records"][:2])
    result = replay(evidence)
    assert not result["behavior"] and result["counts"]["not_run"] == 29


def test_capture_and_hash(evidence, tmp_path):
    frame = evidence["records"][0]["frames"][0]
    raw = base64.b64encode(json.dumps(frame).encode()).decode()
    assert frames("INSTRUMENTATION_STATUS: frame=" + raw + "\nINSTRUMENTATION_STATUS_CODE: 1") == [frame]
    path = tmp_path / "evidence"
    path.write_text(json.dumps(evidence))
    checksum = hashlib.sha256(path.read_bytes()).hexdigest()
    assert verify(path, checksum)["recorded"] == 31
    path.write_bytes(path.read_bytes() + b" ")
    with pytest.raises(ValueError):
        verify(path, checksum)
