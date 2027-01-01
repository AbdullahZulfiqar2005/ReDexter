"""Separate fresh-signature UI comparison for a private, disposable accelerated worker."""
import argparse
from contextlib import redirect_stdout
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory

from benchmarks.colab.android import Android
from benchmarks.colab.device import disposable, observe
from benchmarks.colab.inputs import digest
from benchmarks.colab.runner import enroll, run_app
from benchmarks.phase2.run import acquire
from benchmarks.phase8.trial import score, validate
from .compare import PIN
from .summarize import read


def classify(app, arm, screens):
    """Check both actions against the declared text, including unchanged labels."""
    if app["steps"] != ["launch", "restart"] or len(screens) != 2 or not all(screens):
        return "unobserved"
    expected = app["edits"][arm]["expected"] if arm in app["edits"] else app["baseline"]
    if len(expected) != 2:
        raise ValueError("invalid screen plan")
    alternatives = [app["baseline"], *(edit["expected"] for edit in app["edits"].values())]
    for i, (screen, required) in enumerate(zip(screens, expected)):
        if not set(required) <= screen:
            return "mismatch"
        if any((set(other[i]) - set(required)) & screen for other in alternatives):
            return "ambiguous"
    return "matched"


def outcome(records):
    if records["original"]["ui"] != "matched":
        return "baseline_unverified"
    if any(records[k]["ui"] != "matched" for k in ("package", "smali", "noop")):
        return "controls_unverified"
    return records["request"]["ui"]


def observe_arm(device, app, arm, apk, work):
    """Capture the exact launch and restart sequence. A reset failure aborts the trial."""
    package = app["package"]
    screens, hashes = [], []
    if "Success" not in device.adb("install", apk):
        raise RuntimeError("install failed")
    try:
        for step in app["steps"]:
            device.adb("shell", "am", "force-stop", package)
            launch = device.adb("shell", "am", "start", "-W", "-n", package + "/" + app["activity"])
            if "Status: ok" not in launch:
                raise RuntimeError("launch failed")
            dst = "/sdcard/phase9.xml"
            device.adb("shell", "rm", "-f", dst)
            device.adb("shell", "uiautomator", "dump", dst)
            xml = device.adb("exec-out", "cat", dst)
            saved = work / (arm + "-" + step + ".xml")
            saved.write_text(xml)
            hashes.append(digest(saved))
            screens.append(observe(xml, package)[0])
    finally:
        if "Success" not in device.adb("uninstall", package):
            raise RuntimeError("failed to reset disposable app")
    return dict(ui=classify(app, arm, screens), screens=hashes)


def run(app, tools, device, folder, output, pins):
    if not acquire(app, folder):
        raise RuntimeError("pinned release unavailable")
    device.adb("shell", "cmd", "connectivity", "airplane-mode", "enable")
    device.adb("shell", "svc", "wifi", "disable")
    if device.adb("shell", "settings", "get", "global", "airplane_mode_on") != "1":
        raise RuntimeError("airplane mode not confirmed")
    original = folder / app["apk"]
    tools.inspect(original, app)
    records = {"original": observe_arm(device, app, "original", original, output)}

    def save():
        (output / "checkpoint").write_text(json.dumps(records, indent=2))
        (output / "checkpoint").replace(output / "records.json")

    save()
    report = {"apps": enroll({"apps": [app]})}
    with (folder / "private.log").open("w") as log, redirect_stdout(log):
        run_app(tools, None, "separate UI comparison", app, folder, folder, report)
    variants = report["apps"][app["id"]]["variants"]
    for name, result in variants.items():
        if name == "original":
            continue
        path = folder / app["id"] / name / "test.apk"
        row = records[name] = dict(ui="unobserved", strict=result.get("redecode"))
        if result.get("payload") == "passed" and digest(path) == result["apk_sha256"]:
            row["dex_matches_pin"] = pins[name].get("dex") == result["dex"]
            if row["dex_matches_pin"]:
                row.update(observe_arm(device, app, name, path, output))
        save()
    return dict(outcome=outcome(records), wrong_detected=records.get("wrong", {}).get("ui"))


def main(baseline, retry, index, output):
    if os.environ.get("REDEXTER_PRIVATE_WORKER") != "1" or not os.access("/dev/kvm", os.R_OK | os.W_OK):
        raise RuntimeError("requires a dedicated private accelerated Android worker")
    path = baseline / "manifest.json"
    previous = read(baseline / "report.json")
    score(path, previous, PIN)
    app = validate(path)[index - 1]
    if app["steps"] != ["launch", "restart"]:
        raise ValueError("unregistered actions")
    pins = previous["apps"][app["id"]]["variants"].copy()
    if pins["request"]["status"] == "blocked":
        followup = read(retry)
        if followup["manifest"] != PIN:
            raise ValueError("wrong follow-up")
        pins["request"] = followup["apps"][app["id"]]
    output.mkdir()
    with TemporaryDirectory() as tmp:
        folder = Path(tmp)
        tools = Android(folder)
        versions = tools.prepare()
        with disposable(tools, True) as (device, reason):
            if device is None:
                raise RuntimeError(reason)
            result = run(app, tools, device, folder, output, pins)
        result.update(index=index, tools=versions, manifest=PIN, retry_sha256=digest(retry))
        (output / "summary.json").write_text(json.dumps(result, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline", type=Path)
    parser.add_argument("retry", type=Path)
    parser.add_argument("index", type=int, choices=range(1, 26))
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    main(args.baseline, args.retry, args.index, args.output)
