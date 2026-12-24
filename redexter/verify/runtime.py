"""Stage 4: Android device/emulator install, launch, monkey smoke test, and logcat crash detection."""

from __future__ import annotations

import re
import subprocess
import time
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path

from redexter.config import Toolchain


@dataclass
class VerificationResult:
    apk_path: Path
    package: str
    device_serial: str
    installed: bool
    launched: bool
    fatal_exceptions: list[str] = field(default_factory=list)
    monkey_exit_code: int = -1
    seconds: float = 0.0
    notes: str = ""

    @property
    def boot_passed(self) -> bool:
        return self.installed and self.launched and len(self.fatal_exceptions) == 0


def list_connected_devices(toolchain: Toolchain) -> list[str]:
    if not toolchain.adb_bin:
        return []
    proc = subprocess.run([toolchain.adb_bin, "devices"], capture_output=True, text=True, timeout=15)
    serials: list[str] = []
    for line in proc.stdout.splitlines()[1:]:
        parts = line.strip().split()
        if len(parts) >= 2 and parts[1] == "device":
            serials.append(parts[0])
    return serials


def find_launcher_activity(manifest_path: Path, package: str) -> str:
    """Parse AndroidManifest.xml to find the MAIN/LAUNCHER activity component."""
    if not manifest_path.is_file():
        return ""
    ns = "{http://schemas.android.com/apk/res/android}"
    try:
        root = ET.parse(manifest_path).getroot()
    except ET.ParseError:
        return ""
    for act in root.findall(".//activity"):
        for intent in act.findall("intent-filter"):
            actions = [a.attrib.get(f"{ns}name", "") for a in intent.findall("action")]
            cats = [c.attrib.get(f"{ns}name", "") for c in intent.findall("category")]
            if "android.intent.action.MAIN" in actions and "android.intent.category.LAUNCHER" in cats:
                name = act.attrib.get(f"{ns}name", "")
                if name.startswith("."):
                    return f"{package}/{package}{name}"
                if "." not in name:
                    return f"{package}/{package}.{name}"
                return f"{package}/{name}"
    return ""


def verify_apk_on_device(
    apk_path: Path,
    package: str,
    toolchain: Toolchain,
    launcher_component: str = "",
    device_serial: str = "",
    monkey_events: int = 50,
    log_path: Path | None = None,
) -> VerificationResult:
    """Install APK, clear logcat, launch main activity, run monkey smoke test, check FATAL EXCEPTION."""
    t0 = time.monotonic()
    devices = list_connected_devices(toolchain)
    if not device_serial:
        if not devices:
            return VerificationResult(
                apk_path=apk_path,
                package=package,
                device_serial="",
                installed=False,
                launched=False,
                notes="No connected Android device or emulator found via adb devices.",
            )
        device_serial = devices[0]

    adb = [toolchain.adb_bin, "-s", device_serial]

    # Uninstall previous copy to avoid signing conflicts (Execution Plan §14.2)
    subprocess.run([*adb, "uninstall", package], capture_output=True, text=True, timeout=30)

    inst = subprocess.run([*adb, "install", "-r", str(apk_path)], capture_output=True, text=True, timeout=60)
    installed = inst.returncode == 0 and "Success" in inst.stdout
    if not installed:
        return VerificationResult(
            apk_path=apk_path,
            package=package,
            device_serial=device_serial,
            installed=False,
            launched=False,
            seconds=round(time.monotonic() - t0, 2),
            notes=f"adb install failed: {(inst.stdout + ' ' + inst.stderr).strip()[:200]}",
        )

    subprocess.run([*adb, "logcat", "-c"], capture_output=True, text=True, timeout=15)

    # Launch app
    if launcher_component:
        launch = subprocess.run([*adb, "shell", "am", "start", "-W", "-n", launcher_component], capture_output=True, text=True, timeout=30)
    else:
        launch = subprocess.run([*adb, "shell", "monkey", "-p", package, "-c", "android.intent.category.LAUNCHER", "1"], capture_output=True, text=True, timeout=30)
    launched = launch.returncode == 0 and "Error" not in launch.stderr
    time.sleep(2.0)

    # Smoke test
    monkey = subprocess.run(
        [*adb, "shell", "monkey", "-p", package, "--throttle", "100", "--pct-syskeys", "0", str(monkey_events)],
        capture_output=True,
        text=True,
        timeout=60,
    )
    logcat = subprocess.run([*adb, "logcat", "-d"], capture_output=True, text=True, timeout=30)
    full_log = logcat.stdout

    fatals = [
        ln.strip()
        for ln in full_log.splitlines()
        if "FATAL EXCEPTION" in ln or (package in ln and re.search(r"AndroidRuntime|Exception|Error", ln))
    ]

    if log_path is not None:
        log_path.parent.mkdir(parents=True, exist_ok=True)
        log_path.write_text(
            f"# DEVICE: {device_serial}\n# INSTALLED: {installed}\n# LAUNCHED: {launched}\n"
            f"# MONKEY_EXIT: {monkey.returncode}\n# FATAL_COUNT: {len(fatals)}\n\n"
            f"=== MONKEY ===\n{monkey.stdout}\n{monkey.stderr}\n\n=== LOGCAT (TAIL) ===\n"
            + "\n".join(full_log.splitlines()[-200:]),
            encoding="utf-8",
        )

    return VerificationResult(
        apk_path=apk_path,
        package=package,
        device_serial=device_serial,
        installed=installed,
        launched=launched,
        fatal_exceptions=fatals[:20],
        monkey_exit_code=monkey.returncode,
        seconds=round(time.monotonic() - t0, 2),
        notes="boot_pass" if (installed and launched and not fatals) else "crash_or_launch_fail",
    )
