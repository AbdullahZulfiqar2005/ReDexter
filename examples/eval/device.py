"""Compare calculator UI results on the disposable ReDexter API 28 AVD."""
import hashlib
import json
import shlex
import subprocess
import sys
import time
import xml.etree.ElementTree as ET
from pathlib import Path

PACKAGE = "dudeofx.eval"
CASES = {"7+8": "15.0", "3*0": "0.0", "2+3*4": "14.0", "sqrt(9)": "3.0",
         "x=5": "5.0", "x+3": "8.0", "1.5+2.25": "3.75", "10-2": "8.0", "9/2": "4.5"}


def adb(*args):
    return subprocess.check_output(["adb", "-s", "emulator-5580", *args], timeout=70)


def run(apk, directory):
    directory.mkdir()
    if adb("shell", "pm", "path", PACKAGE).strip():
        adb("uninstall", PACKAGE)
    install = adb("install", str(apk)).decode()
    if "Success" not in install:
        raise RuntimeError(install)
    adb("logcat", "-c")
    launch = adb("shell", "am", "start", "-W", "-n", PACKAGE + "/.EvalScreen").decode()
    (directory / "launch.txt").write_text(install + launch)
    if "Status: ok" not in launch:
        raise RuntimeError(launch)
    time.sleep(3)
    results = {}
    for index, (expression, expected) in enumerate(CASES.items(), 1):
        adb("shell", "input text " + shlex.quote(expression))
        adb("shell", "input tap 500 910")
        time.sleep(0.6)
        adb("shell", "uiautomator dump /sdcard/eval.xml")
        xml = adb("exec-out", "cat", "/sdcard/eval.xml")
        (directory / f"{index}.xml").write_bytes(xml)
        values = [n.get("text") for n in ET.fromstring(xml).iter("node")
                  if n.get("package") == PACKAGE and n.get("text", "").startswith("> ")]
        print(directory.name, expression, values[-1:] , flush=True)
        if not values or values[-1] != f"> {expression}\n{expected}":
            (directory / "failed.png").write_bytes(adb("exec-out", "screencap", "-p"))
            raise RuntimeError(f"Unexpected output for {expression}: {values}")
        results[expression] = values[-1].splitlines()[-1]
    adb("shell", "input keyevent BACK")
    time.sleep(1)
    (directory / "screen.png").write_bytes(adb("exec-out", "screencap", "-p"))
    crashes = adb("logcat", "-b", "crash", "-d").decode()
    (directory / "crash.log").write_text(crashes)
    if "FATAL EXCEPTION" in crashes:
        raise RuntimeError(crashes)
    return {"apk_sha256": hashlib.sha256(apk.read_bytes()).hexdigest(), "values": results}


def main():
    if adb("emu", "avd", "name").decode().splitlines()[0] != "redexter28":
        sys.exit("Only run on the dedicated redexter28 emulator.")
    if b"540x960" not in adb("shell", "wm", "size"):
        sys.exit("Expected the 540x960 demo screen.")
    root = Path(sys.argv[1])
    out = root / "device"
    out.mkdir()
    original = run(Path("inputs/eval.apk"), out / "original")
    rebuilt = run(root / "project/app/build/outputs/apk/debug/app-debug.apk", out / "rebuilt")
    report = {"original": original, "rebuilt": rebuilt,
              "matched": original["values"] == rebuilt["values"]}
    (out / "report.json").write_text(json.dumps(report, indent=2))
    if not report["matched"]:
        sys.exit("Outputs differ")


if __name__ == "__main__":
    main()
