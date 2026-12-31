"""Re-evaluate private Android evidence against frozen application-specific oracles."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re

from benchmarks.colab.inputs import unique
from benchmarks.phase6.prepare import ROOT, cases

STEPS = {
    "heading": ["launch", "restart"],
    "chess": ["launch", "still", "restart"],
    "toy": ["digits", "bye", "ring"],
    "timer": ["inspection", "running", "later", "stop", "stopped"],
    "page": ["entry", "clear", "append"],
    "signboard": ["dialog", "persist"],
}
ORDER = ["original", "request", "wrong", "noop", "smali", "package"]


def one(frame, key):
    values = [v["text"] for v in frame["views"] if v["id"] == key or v["class"] == key]
    return values[0] if len(values) == 1 else None


def clock_value(value):
    if value is None or not re.fullmatch(r"\d{2}:\d{2}:\d{3}", value):
        return None
    minutes, seconds, millis = map(int, value.split(":"))
    return (minutes * 60 + seconds) * 1000 + millis if seconds < 60 else None


def oracle(name, arm, frames):
    changed = arm == "request"
    words = [Counter(n["text"] for n in f["views"]) for f in frames]
    editor = "android.widget.EditText"
    if name == "heading":
        goal = {"request": "[0]", "wrong": "x0"}.get(arm, "0")
        return all(s["TC"] and s[goal] and (goal == "[0]" or not s["[0]"])
                   and (goal == "x0" or not s["x0"]) for s in words)
    if name == "chess":
        goal = "10:00 min" if changed else "10:00"
        return (frames[1]["ms"] - frames[0]["ms"] >= 1000 and all(
            one(f, k) == goal for f in frames for k in ("t_Player1", "t_Player2")))
    if name == "toy":
        return [one(f, "display") for f in frames] == ["12", "Bye" if changed else "", ""]
    if name == "page":
        cleared = "Draft" if changed else ""
        return [one(f, editor) for f in frames] == ["abc", cleared, cleared + "z"]
    if name == "signboard":
        goal = "apply" if changed else "ok"
        return (all((one(f, "button1") or "").lower() == goal and
                    (one(f, "button2") or "").lower() == "cancel" for f in frames)
                and one(frames[1], editor) == "trial" and one(frames[0], editor) != "trial")
    if name == "timer":
        goal = "Solve!" if changed else "Go!"
        times = [clock_value(one(f, "timer")) for f in frames[1:]]
        return (one(frames[0], "scramble") == "Begin inspection!" and
                all(one(f, "scramble") == goal for f in frames[1:3]) and
                None not in times and times[0] < times[1] <= times[2] == times[3]
                and frames[4]["ms"] - frames[3]["ms"] >= 1000)
    raise ValueError("unknown scenario")


def evaluate(row):
    case, frames = row["case"], row["frames"]
    name, arm = case["app"], case["arm"]
    steps = STEPS[name]
    if [f["step"] for f in frames] != steps[:len(frames)]:
        raise ValueError("out-of-order observations")
    last = -1
    for f in frames:
        if type(f["ms"]) is not int or f["ms"] <= last or not f["views"]:
            raise ValueError("invalid observation timestamp or empty frame")
        last = f["ms"]
        for n in f["views"]:
            if n["package"] != case["package"] or not all(
                    isinstance(n[k], str) for k in ("text", "class", "id")):
                raise ValueError("foreign or malformed widget")
    if row["status"] == "blocked":
        return "blocked"
    if (row["status"] != "completed" or row["stage"] != "finished"
            or row["reset"] is not True or len(frames) != len(steps)):
        raise ValueError("incomplete observation presented as complete")
    ok = oracle(name, arm, frames)
    if arm == "wrong":
        ok = ok and not oracle(name, "request", frames)
    return "passed" if ok else "failed"


def replay(data):
    expected = sorted(cases(), key=lambda r: ORDER.index(r["arm"]))
    if data["schema"] != 1 or data["status"] not in ("running", "finished", "setup"):
        raise ValueError("invalid trial")
    if not all(re.fullmatch(r"[0-9a-f]{64}", data.get(key, "")) for key in ("runner", "observer")):
        raise ValueError("missing observer or runner digest")
    rows = data["records"]
    if [r["case"] for r in rows] != expected[:len(rows)]:
        raise ValueError("trial does not match the ordered APK manifest")
    if data["status"] == "finished" and len(rows) != len(expected):
        raise ValueError("missing records")
    if rows and (not data.get("device") or data["status"] == "setup"):
        raise ValueError("missing device identity")
    results = {name: {} for name in STEPS}
    for i, case in enumerate(expected):
        outcome = evaluate(rows[i]) if i < len(rows) else "not_run"
        results[case["app"]][case["arm"]] = outcome
    good = [n for n, a in results.items() if all(a[k] == "passed" for k in
            ("original", "package", "smali", "noop", "request"))]
    strict = []
    for row in expected:
        if row["arm"] != "request" or row["app"] not in good:
            continue
        builds = json.loads((ROOT / f"benchmarks/phase{row['phase']}/results.json").read_bytes())
        app = builds["apps"][row["app"]]
        if all(app[k].get("redecode") == "passed" for k in ("smali", "noop", "request")):
            strict.append(row["app"])
    return dict(status=data["status"], cases=len(expected), recorded=len(rows), apps=results,
                behavior=good, strict_and_behavior=strict,
                wrong_rejected=results["heading"]["wrong"] == "passed",
                counts=dict(Counter(s for a in results.values() for s in a.values())))


def verify(path, expected_hash):
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != expected_hash:
        raise ValueError("evidence digest mismatch")
    result = replay(json.loads(raw, object_pairs_hook=unique))
    return dict(result, evidence_sha256=expected_hash)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("evidence", type=Path)
    parser.add_argument("--sha256", required=True)
    args = parser.parse_args()
    print(json.dumps(verify(args.evidence, args.sha256), indent=2))
