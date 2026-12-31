"""Separate KVM comparison. Only public inputs and aggregate outputs."""
from contextlib import redirect_stdout
import hashlib
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

from benchmarks.colab.android import Android
from benchmarks.colab.inputs import digest, inspect_zip, manifest
from benchmarks.colab.runner import enroll, run_app
from benchmarks.phase2.run import acquire
from benchmarks.phase6.prepare import cases, ROOT
from benchmarks.phase6 import run
from benchmarks.phase7.replay import ORDER, evaluate, STEPS


def payload(apk):
    return hashlib.sha256(json.dumps(inspect_zip(apk), sort_keys=True).encode()).hexdigest()


def compare(name, work, device):
    pins = json.loads((ROOT / "benchmarks/phase6/payloads.json").read_bytes())
    group = [r for r in cases() if r["app"] == name]
    phase = group[0]["phase"]
    spec = manifest(ROOT / f"benchmarks/phase{phase}/protocol.json")
    app = next(a for a in spec["apps"] if a["id"] == name)
    android = Android(work)
    android.prepare()
    if not acquire(app, work):
        raise RuntimeError("pinned F-Droid release unavailable")
    state = {"apps": enroll({"apps": [app]})}
    with (work / "build.log").open("w") as log, redirect_stdout(log):
        run_app(android, None, "separate trial", app, work, work, state)
    summary = dict(app=name, trial="public-input re-sign", arms={})
    records = []
    for row in sorted(group, key=lambda r: ORDER.index(r["arm"])):
        arm = row["arm"]
        info = state["apps"][name]["variants"][arm]
        path = work / app["apk"] if arm == "original" else work / name / arm / "test.apk"
        entry = summary["arms"][arm] = dict(status="blocked", stage=info.get("stage", "build"))
        if not path.is_file() or (arm != "original" and info.get("payload") != "passed"):
            continue
        actual = digest(path)
        if arm == "original" and actual != row["sha256"]:
            raise ValueError("wrong original")
        entry["same_payload"] = payload(path) == pins[name + "/" + arm]
        entry["strict"] = info.get("redecode") == "passed" if arm not in ("original","package") else None
        case = dict(row, sha256=actual)
        print("Testing", name, arm, flush=True)
        record = run.run_case(case, path, work)
        records.append(record)
        if not record["reset"]:
            raise RuntimeError("could not reset disposable emulator")
        entry.update(status=evaluate(record), stage=record["stage"], frames=len(record["frames"]))
        if record["status"] == "blocked":
            reason = record.get("reason", "")
            entry["reason"] = next((k for k in ("missing", "input failed", "text entry failed",
                "SecurityException", "timed out", "install failed") if k in reason), "incomplete")
    summary["evidence_sha256"] = run.sha(json.dumps([device, records], sort_keys=True).encode())
    return summary


def main(name):
    if os.getenv("GITHUB_ACTIONS") != "true" or not os.access("/dev/kvm", os.R_OK) or name not in STEPS:
        raise RuntimeError("requires the isolated hosted trial")
    run.DRIVER = Path(os.environ["RUNNER_TEMP"]) / "trial/observer.apk"
    run.ADB = str(Path(os.environ["ANDROID_HOME"]) / "platform-tools/adb")
    device = run.setup()
    with TemporaryDirectory(dir=os.environ["RUNNER_TEMP"]) as tmp:
        summary = compare(name, Path(tmp), device)
    print("TRIAL_RESULT " + json.dumps(summary), flush=True)


if __name__ == "__main__":
    main(sys.argv[1])
