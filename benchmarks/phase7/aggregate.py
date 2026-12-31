"""Check and combine public per-scenario summaries. Raw UI replay happens on the worker."""
import argparse
import json
from pathlib import Path
import re

from benchmarks.colab.inputs import unique
from benchmarks.phase6.prepare import cases
from .replay import STEPS


def aggregate(log, selected):
    names = set(selected)
    if not names or not names <= STEPS.keys():
        raise ValueError("unknown scenarios")
    reports = {}
    for line in log.splitlines():
        if "TRIAL_RESULT {" not in line:
            continue
        data = json.loads(line.split("TRIAL_RESULT ", 1)[1], object_pairs_hook=unique)
        name = data["app"]
        if name in reports or name not in names or data["trial"] != "public-input re-sign":
            raise ValueError("unexpected or duplicate trial")
        if not re.fullmatch("[0-9a-f]{64}", data["evidence_sha256"]):
            raise ValueError("invalid evidence digest")
        expected = {c["arm"] for c in cases() if c["app"] == name}
        if data["arms"].keys() != expected:
            raise ValueError("incomplete comparison")
        for arm, record in data["arms"].items():
            if record["status"] not in ("passed", "failed", "blocked"):
                raise ValueError("unexpected status")
            if record["status"] != "blocked":
                if (record["stage"] != "finished" or record["frames"] != len(STEPS[name])
                        or type(record["same_payload"]) is not bool):
                    raise ValueError("missing observation evidence")
        reports[name] = data
    if reports.keys() != names:
        raise ValueError("missing scenario")
    behavior, matched, strict = [], [], []
    for name, trial in sorted(reports.items()):
        required = [v for arm, v in trial["arms"].items() if arm != "wrong"]
        if all(v["status"] == "passed" for v in required):
            behavior.append(name)
            if all(v["same_payload"] for v in required):
                matched.append(name)
                if all(trial["arms"][key]["strict"] is True for key in ("smali", "noop", "request")):
                    strict.append(name)
    negative = reports.get("heading", {}).get("arms", {}).get("wrong", {})
    return dict(trial="public-input re-sign", apps=reports, behavior=behavior,
                matching_payload_and_behavior=matched, strict_matching_behavior=strict,
                negative_detected=negative.get("status") == "passed" if negative else None)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("log", type=Path)
    parser.add_argument("--apps", nargs="+", default=list(STEPS))
    args = parser.parse_args()
    print(json.dumps(aggregate(args.log.read_text(), args.apps), indent=2, sort_keys=True))
