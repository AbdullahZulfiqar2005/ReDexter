"""Public input only. Launch comparison on a disposable hosted emulator."""
import json
from pathlib import Path
import re
import subprocess
import tempfile
import time

from benchmarks.colab.android import Android
from benchmarks.phase2.run import acquire

PACKAGE = "org.fdroid.fdroid"
APP = dict(id="fdroid", package=PACKAGE, apk="org.fdroid.fdroid_2000053.apk", size=12774751,
           sha256="dac55a0d17b1edf7e7286b48cfbd70c7c52fbb32a00af062c68830a437c47959")
DEX = {"classes.dex": "ce1ad35b69257f132be294fc31373854e54c7c2b09f8c7196932f34aa041c5b8",
       "classes2.dex": "0bc1d43f3edde0bcdd26832274ddead6e33f22643e4e3472f0f1db1031e122a0",
       "classes3.dex": "1ac73053e99504e12b9f448f73fd06e72b14eaabe5a0160d8950e5319c85d76a"}


def adb(*args):
    return subprocess.run(["adb", "-s", "emulator-5580", *args], check=True, timeout=90,
                          capture_output=True, text=True).stdout.strip()


def launch(path):
    if "Success" not in adb("install", str(path)):
        raise RuntimeError("install failed")
    observed = []
    try:
        component = adb("shell", "cmd", "package", "resolve-activity", "--brief",
                        "-a", "android.intent.action.MAIN", "-c", "android.intent.category.LAUNCHER",
                        PACKAGE).splitlines()[-1]
        if not re.fullmatch(re.escape(PACKAGE) + r"/[.\w]+", component):
            raise RuntimeError("launcher unresolved")
        for _ in range(2):
            adb("shell", "am", "force-stop", PACKAGE)
            status = adb("shell", "am", "start", "-W", "-n", component)
            time.sleep(6)
            window = adb("shell", "dumpsys", "window", "windows")
            observed.append("Status: ok" in status and any(
                "mCurrentFocus=" in line and PACKAGE + "/" in line for line in window.splitlines()))
    finally:
        if "Success" not in adb("uninstall", PACKAGE):
            raise RuntimeError("reset failed")
    return observed


def compare(work):
    if not acquire(APP, work):
        raise RuntimeError("pinned APK unavailable")
    original = work / APP["apk"]
    tools = Android(work)
    tools.prepare()
    meta = tools.inspect(original, APP)
    src = work / "source"
    tools.decode(original, meta, src)
    build = work / "build"
    build.mkdir()
    paths = tools.assemble(src, meta, build)
    rebuilt, hashes = tools.package(original, meta, paths, build, lambda stage: None)
    if hashes["dex"] != DEX:
        raise RuntimeError("different DEX inventory")
    adb("wait-for-device")
    for _ in range(90):
        if adb("shell", "getprop", "sys.boot_completed") == "1":
            break
        time.sleep(2)
    else:
        raise RuntimeError("boot timeout")
    adb("shell", "svc", "wifi", "disable")
    adb("shell", "svc", "data", "disable")
    adb("shell", "wm", "dismiss-keyguard")
    results = {name: launch(path) for name, path in (("original", original), ("fresh_signature", rebuilt))}
    print(json.dumps(results))
    if not all(all(arm) for arm in results.values()):
        raise RuntimeError("foreground check incomplete")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as folder:
        compare(Path(folder))
