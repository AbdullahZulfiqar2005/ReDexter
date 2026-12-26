"""Comparison on the disposable ReDexter Android 28 AVD (540x960)."""
from pathlib import Path
import json
import sys
import time
import xml.etree.ElementTree as ET

from redexter.stages.extract import compute_sha256
import subprocess

PKG = "com.physphil.android.unitconverterultimate"
SERIAL = "emulator-5580"


def adb(*args):
    return subprocess.check_output(["adb", "-s", SERIAL, *args], timeout=80)


def test(apk, out):
    if adb("emu", "avd", "name").decode().splitlines()[0] != "redexter28":
        raise RuntimeError("This check requires the disposable redexter28 AVD")
    if b"540x960" not in adb("shell", "wm", "size"):
        raise RuntimeError("Unexpected emulator resolution")
    out.mkdir(parents=True, exist_ok=False)
    if subprocess.run(["adb", "-s", SERIAL, "shell", "pm", "path", PKG], capture_output=True).stdout:
        adb("uninstall", PKG)
    if b"Success" not in adb("install", str(apk)):
        raise RuntimeError("Installation failed")
    adb("logcat", "-c")
    launch = adb("shell", "am", "start", "-W", "-n", PKG + "/.MainActivity")
    (out / "launch.log").write_bytes(launch)
    time.sleep(3)
    adb("shell", "input tap 430 705")
    values = []
    for index, (tap, expected) in enumerate([(None, "1000000"), ("314 483", "100"), ("31 365", "0.0001")]):
        if tap:
            adb("shell", "input tap " + tap)
        time.sleep(1)
        adb("shell", "uiautomator dump /sdcard/rd.xml")
        xml = adb("exec-out", "cat", "/sdcard/rd.xml")
        (out / f"{index}.xml").write_bytes(xml)
        nodes = ET.fromstring(xml).iter("node")
        text = {n.get("resource-id").split("/")[-1]: n.get("text") for n in nodes if n.get("package") == PKG}
        value = text.get("header_value_to")
        values.append(dict(source=text.get("header_text_unit_from"), target=text.get("header_text_unit_to"),
                           observed=value, expected=expected, passed=value == expected))
        print(values[-1], flush=True)
    (out / "screen.png").write_bytes(adb("exec-out", "screencap", "-p"))
    crash = adb("logcat", "-b", "crash", "-d")
    (out / "crash.log").write_bytes(crash)
    ok = b"Status: ok" in launch and b"FATAL EXCEPTION" not in crash and all(x["passed"] for x in values)
    (out / "report.json").write_text(json.dumps(dict(sha256=compute_sha256(apk), checks=values, passed=ok), indent=2))
    return ok


if __name__ == "__main__":
    sys.exit(0 if test(Path(sys.argv[1]), Path(sys.argv[2])) else 1)
