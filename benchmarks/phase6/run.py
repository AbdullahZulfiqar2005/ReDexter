"""Run only in a private Colab VM on the dedicated trial AVD. No production devices."""
import base64
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import zipfile

BASE = Path("/content")
ADB = str(BASE / "sdk/platform-tools/adb")
LITE = os.environ.get("TRIAL_IMAGE") == "27"
SERIAL = "emulator-5582" if LITE else "emulator-5580"
AVD = "lite" if LITE else "trial"
DRIVER = Path(__file__).resolve().parent / "observer.apk"
OBSERVER = "org.redexter.observer"


def sha(data):
    return hashlib.sha256(data).hexdigest()


def adb(*args, timeout=180):
    p = subprocess.run([ADB, "-s", SERIAL, *args], capture_output=True, text=True,
                       timeout=timeout, errors="replace")
    if p.returncode:
        raise RuntimeError((p.stderr + p.stdout)[:400])
    return p.stdout.strip()


def setup():
    for _ in range(300):
        try:
            if adb("shell", "getprop", "sys.boot_completed", timeout=20) == "1":
                break
        except (subprocess.TimeoutExpired, RuntimeError):
            pass
        time.sleep(5)
    else:
        raise RuntimeError("boot timeout")
    if AVD not in adb("emu", "avd", "name").splitlines():
        raise RuntimeError("unexpected emulator")
    settings = ["svc wifi disable", "svc data disable"]
    if LITE:
        if "OK" not in adb("emu", "gsm", "data", "off"):
            raise RuntimeError("emulated mobile data still enabled")
    else:
        settings.append("cmd connectivity airplane-mode enable")
    settings.extend(["input keyevent 82", "wm dismiss-keyguard"])
    for key in ["window_animation_scale", "transition_animation_scale", "animator_duration_scale"]:
        settings.append("settings put global " + key + " 0")
    adb("shell", " && ".join(settings), timeout=300)
    if LITE:
        # Android 8 does not allow an ordinary shell to broadcast AIRPLANE_MODE.
        # Android tears down its network routes asynchronously.
        for attempt in range(7):
            routes = adb("shell", "ip route show table all") + "\n" + adb("shell", "ip -6 route show table all")
            defaults = [line for line in routes.splitlines() if line.strip().startswith("default ")]
            if not defaults:
                break
            print("Waiting for offline guest", defaults, flush=True)
            time.sleep(10)
        else:
            raise RuntimeError("guest still has a default network route")
    elif adb("shell", "settings get global airplane_mode_on") != "1":
        raise RuntimeError("airplane mode not confirmed")
    if "Success" not in adb("install", "-r", "-t", str(DRIVER)):
        raise RuntimeError("observer not installed")
    fingerprint = adb("shell", "getprop ro.build.fingerprint")
    print("Ready", fingerprint, flush=True)
    return fingerprint


def frames(output):
    return [json.loads(base64.b64decode(line.split("=", 1)[1], validate=True))
            for line in output.splitlines() if line.startswith("INSTRUMENTATION_STATUS: frame=")]


def run_case(row, path, work):
    pkg = row["package"]
    result = dict(case=row, status="blocked", frames=[], stage="install")
    started = time.monotonic()
    try:
        if "Success" not in adb("install", "-t", str(path)):
            raise RuntimeError("app install failed")
        result["stage"] = "observe"
        output = adb("shell", "am", "instrument", "-w", "-r", "-e", "pkg", pkg, "-e",
                     "activity", row["activity"], "-e", "scenario", row["app"],
                     OBSERVER + "/.Observer", timeout=360)
        (work / (row["app"] + "-" + row["arm"] + ".log")).write_text(output)
        result["frames"] = frames(output)
        if "INSTRUMENTATION_RESULT: trial=complete" not in output.splitlines():
            reason = next((s for s in output.splitlines() if s.startswith("INSTRUMENTATION_RESULT: trial=")), "")
            raise RuntimeError(reason or "incomplete instrumentation")
        result.update(status="completed", stage="finished")
    except Exception as exc:
        result["reason"] = str(exc)[:400]
    finally:
        try:
            if "Success" not in adb("uninstall", pkg):
                raise RuntimeError("uninstall failed")
            result["reset"] = True
        except Exception:
            result.update(reset=False, status="blocked", reason="reset failed")
    result["seconds"] = round(time.monotonic()-started, 2)
    return result


def main(folder):
    import google.colab
    if folder.parent != BASE or (BASE / "drive/MyDrive").exists():
        raise RuntimeError("fresh Colab without Drive required")
    folder.mkdir()
    with zipfile.ZipFile(BASE / "cases.zip") as bundle:
        cases = json.loads(bundle.read("cases.json"))
        for row in cases:
            key = row["app"] + "/" + row["arm"] + ".apk"
            data = bundle.read(key)
            if sha(data) != row["sha256"]:
                raise ValueError("wrong APK")
            (folder / (row["sha256"] + ".apk")).write_bytes(data)
    report = dict(schema=1, observer=sha(DRIVER.read_bytes()),
                  runner=sha(Path(__file__).read_bytes()), records=[], status="setup")

    def save():
        temp = folder / "checkpoint"
        temp.write_text(json.dumps(report))
        temp.replace(folder / "evidence.json")

    save()
    report["device"] = setup()
    report["status"] = "running"
    order = ["original", "request", "wrong", "noop", "smali", "package"]
    for row in sorted(cases, key=lambda r: order.index(r["arm"])):
        print("Starting", row["app"], row["arm"], flush=True)
        result = run_case(row, folder / (row["sha256"] + ".apk"), folder)
        report["records"].append(result)
        save()
        print(result["status"], result.get("reason", ""), result["seconds"], flush=True)
        if not result["reset"]:
            raise RuntimeError("device state uncertain")
    report["status"] = "finished"
    save()


if __name__ == "__main__":
    main(Path(sys.argv[1]))
