"""Run only against a new disposable AVD created for this job."""
from contextlib import contextmanager
import os
from pathlib import Path
import re
import subprocess
import time
import xml.etree.ElementTree as ET

from .inputs import Blocked, digest


def observe(xml, package, tap=None):
    nodes = [n for n in ET.fromstring(xml).iter("node") if n.get("package") == package]
    values = {n.get("text") for n in nodes if n.get("text")}
    point = None
    if tap:
        matches = [n for n in nodes if n.get("text") == tap and n.get("clickable") == "true"]
        if len(matches) != 1:
            raise Blocked("expected a single visible clickable label")
        left, top, right, bottom = map(int, re.findall(r"\d+", matches[0].get("bounds")))
        point = ((left + right) // 2, (top + bottom) // 2)
    return values, point


def verdict(screens, expected, reject=None):
    def matches(sequence):
        return len(sequence) == len(screens) and all(set(exp) <= screen
                                                    for screen, exp in zip(screens, sequence))
    return matches(expected) and (reject is None or not matches(reject))


class Device:
    def __init__(self, android, serial):
        self.android = android
        self.serial = serial

    def adb(self, *args):
        return self.android.run("adb", "-s", self.serial, *args, timeout=90)

    def test(self, apk, app, work, stage, expected, reject, observations):
        pkg = app["package"]
        stage("install")
        if "Success" not in self.adb("install", apk):
            raise RuntimeError("install failed")
        try:
            screens = []
            for i, action in enumerate(app["steps"]):
                stage(f"ui_{i}")
                if action in ("launch", "restart"):
                    self.adb("shell", "am", "force-stop", pkg)
                    if "Status: ok" not in self.adb("shell", "am", "start", "-W", "-n",
                                                   pkg + "/" + app["activity"]):
                        raise RuntimeError("launch failed")
                else:
                    self.adb("shell", "input", "tap", *point)
                time.sleep(.6)
                path = f"/sdcard/view-{i}.xml"
                self.adb("shell", "rm", "-f", path)
                self.adb("shell", "uiautomator", "dump", path)
                xml = self.adb("exec-out", "cat", path)
                (work / f"screen-{i}.xml").write_text(xml)
                nxt = (app["steps"] + [None])[i+1]
                values, point = observe(xml, pkg, nxt.get("tap") if isinstance(nxt, dict) else None)
                screens.append(values)
                observations.append({"step": i, "matched": set(expected[i]) <= values,
                                     "xml_sha256": digest(work / f"screen-{i}.xml")})
            stage("behavior")
            if not verdict(screens, expected, reject):
                raise ValueError("unexpected screen text or ineffective negative control")
        finally:
            if "Success" not in self.adb("uninstall", pkg):
                raise RuntimeError("failed to reset disposable app state")


@contextmanager
def disposable(android, enabled):
    proc = None
    device, reason = None, "device checks disabled"
    try:
        if enabled:
            try:
                if not os.access("/dev/kvm", os.R_OK | os.W_OK):
                    raise Blocked("no usable /dev/kvm in this runtime")
                sdk = Path(os.environ.get("ANDROID_HOME") or "/opt/android-sdk")
                manager = sdk / "cmdline-tools/latest/bin"
                if not (manager / "sdkmanager").is_file():
                    raise Blocked("Android SDK manager unavailable")
                os.environ["ANDROID_HOME"] = str(sdk)
                os.environ["ANDROID_AVD_HOME"] = str(android.root / "avd")
                (android.root / "avd").mkdir()
                os.environ["PATH"] = f"{manager}:{sdk}/platform-tools:{sdk}/emulator:" + os.environ["PATH"]
                image = "system-images;android-30;google_apis;x86_64"
                if not (sdk / image.replace(";", "/") / "system.img").exists():
                    android.run("sdkmanager", "platform-tools", "emulator", image, timeout=600)
                subprocess.run(["avdmanager", "create", "avd", "-n", "pilot", "-k", image],
                               input=b"no\n", check=True, timeout=60)
                serial = "emulator-5580"
                if serial in android.run("adb", "devices"):
                    raise Blocked("emulator port already in use")
                with (android.root / "emulator.log").open("w") as log:
                    proc = subprocess.Popen(["emulator", "-avd", "pilot", "-port", "5580",
                                             "-no-snapshot", "-no-window", "-no-audio",
                                             "-gpu", "swiftshader", "-wipe-data"],
                                            stdout=log, stderr=subprocess.STDOUT)
                d = Device(android, serial)
                for _ in range(100):
                    if proc.poll() is not None:
                        raise Blocked("emulator exited before startup")
                    try:
                        if d.adb("shell", "getprop", "sys.boot_completed") == "1":
                            if "pilot" not in d.adb("emu", "avd", "name").splitlines():
                                raise Blocked("unexpected AVD identity")
                            d.adb("shell", "input", "keyevent", "82")
                            device, reason = d, None
                            break
                    except RuntimeError:
                        pass
                    time.sleep(2)
                if device is None:
                    raise Blocked("AVD boot timeout")
            except Exception as exc:
                reason = str(exc)
        yield device, reason
    finally:
        if proc is not None and proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
