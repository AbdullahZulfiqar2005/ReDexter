"""Evaluate UI observations without importing the editor or disassembly."""
import json
import os
from pathlib import Path
import re
import subprocess
import time
import xml.etree.ElementTree as ET

CONFIG = json.loads(Path("benchmarks/fare/protocol.json").read_text())
OUT = Path("evidence")


def adb(*args):
    return subprocess.check_output(["adb", *map(str, args)], timeout=40, text=True)


def screen(xml):
    nodes = [n for n in ET.fromstring(xml).iter("node") if n.get("package") == CONFIG["package"]]
    texts = [n.get("text", "") for n in nodes]
    if CONFIG["title"] not in texts:
        raise ValueError("missing resource title")
    button, = [n for n in nodes if n.get("text") == CONFIG["button"] and n.get("clickable") == "true"]
    left, top, right, bottom = map(int, re.findall(r"\d+", button.get("bounds")))
    total, = [int(m[1]) for text in texts if (m := re.fullmatch(r"Total (\d+) credits", text))]
    return total, ((left + right) // 2, (top + bottom) // 2)


def compare(arm, values):
    case = CONFIG["negative"] if arm == "negative" else CONFIG["edits"].get(arm)
    expected = case["expected"] if case else CONFIG["baseline"]
    matched = values == expected
    passed = (not matched and values == case["actual_control"]) if arm == "negative" else matched
    return {"expected": expected, "matches_target": matched, "passed": passed}


def exercise(arm, record):
    package = CONFIG["package"]
    record["stage"] = "install"
    if "Success" not in adb("install", "-r", OUT / (arm + ".apk")):
        raise ValueError("installation failed")
    record["install"] = "passed"
    record["stage"] = "clear"
    if "Success" not in adb("shell", "pm", "clear", package):
        raise ValueError("could not isolate app data")
    observations = record["observed"] = []
    for i, action in enumerate(CONFIG["actions"]):
        record["stage"] = action + str(i)
        if action in ("launch", "restart"):
            adb("shell", "am", "force-stop", package)
            if "Status: ok" not in adb("shell", "am", "start", "-W", "-n",
                                       package + "/" + CONFIG["activity"]):
                raise ValueError("activity did not launch")
            record[action] = "passed"
        else:
            adb("shell", "input", "tap", *point)
        time.sleep(.5)
        path = f"/sdcard/{arm}-{i}.xml"
        adb("shell", "uiautomator", "dump", path)
        xml = adb("exec-out", "cat", path)
        (OUT / f"{arm}-{i}.xml").write_text(xml)
        value, point = screen(xml)
        observations.append(value)
    record.update(compare(arm, observations), stage="behavior")


def main():
    if os.environ.get("RUNNER_ENVIRONMENT") != "github-hosted":
        raise SystemExit("Hosted benchmark only")
    built = json.loads((OUT / "build.json").read_text())
    results = {}
    for name, info in built.items():
        record = results[name] = {"stage": "not_run"}
        if info["status"] == "passed":
            try:
                exercise(name, record)
            except Exception as exc:
                record.update(passed=False, error=str(exc))
        (OUT / "device.json").write_text(json.dumps(results, indent=2) + "\n")
        print(name, record, flush=True)
    if not all(data.get("passed") or built[name]["status"] == "blocked"
               for name, data in results.items()):
        raise SystemExit("benchmark detected a failure")


if __name__ == "__main__":
    main()
