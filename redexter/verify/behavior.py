"""Automated emulator behavior comparison between original and rebuilt APKs.

Safety guardrail: ONLY operates on the dedicated disposable AVD `redexter28` on `emulator-5580`.
Never touches personal devices or uninstalls personal apps.
"""

from __future__ import annotations

import json
import re
import subprocess
import time
import xml.etree.ElementTree as ET
from dataclasses import asdict, dataclass, field
from pathlib import Path

from redexter.config import Toolchain


REQUIRED_SERIAL = "emulator-5580"
REQUIRED_AVD = "redexter28"


@dataclass
class AppRunSnapshot:
    label: str
    apk_path: str
    installed: bool
    launched: bool
    fatal_exceptions: list[str] = field(default_factory=list)
    visible_texts: list[str] = field(default_factory=list)
    ui_xml_path: str = ""
    screenshot_path: str = ""
    seconds: float = 0.0
    notes: str = ""


@dataclass
class BehaviorComparison:
    package: str
    device_serial: str
    avd_name: str
    original: AppRunSnapshot
    rebuilt: AppRunSnapshot
    launch_match: bool
    zero_crashes_rebuilt: bool
    ui_text_overlap_ratio: float
    checks: dict[str, bool] = field(default_factory=dict)
    passed: bool = False


def verify_dedicated_emulator(toolchain: Toolchain, serial: str = REQUIRED_SERIAL, expected_avd: str = REQUIRED_AVD) -> str:
    """Confirm that `serial` is online and is strictly the disposable `expected_avd`."""
    if not toolchain.adb_bin:
        raise RuntimeError("adb not found")
    if serial != REQUIRED_SERIAL:
        raise RuntimeError(f"Refusing to run on {serial}; only {REQUIRED_SERIAL} ({expected_avd}) is allowed.")
    proc = subprocess.run([toolchain.adb_bin, "-s", serial, "emu", "avd", "name"], capture_output=True, text=True, timeout=15)
    lines = [ln.strip() for ln in proc.stdout.splitlines() if ln.strip() and ln.strip() != "OK"]
    avd = lines[0] if lines else ""
    if avd != expected_avd:
        raise RuntimeError(f"Refusing to run: {serial} AVD is '{avd}', expected '{expected_avd}'.")
    return avd


def _extract_visible_texts(xml_text: str) -> list[str]:
    texts: list[str] = []
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError:
        return texts
    for node in root.iter("node"):
        t = (node.attrib.get("text") or "").strip()
        if t and t not in texts:
            texts.append(t)
    return texts


def _run_single_apk(
    *,
    apk_path: Path,
    package: str,
    label: str,
    out_dir: Path,
    toolchain: Toolchain,
    serial: str = REQUIRED_SERIAL,
    post_launch_actions: list[list[str]] | None = None,
) -> AppRunSnapshot:
    t0 = time.monotonic()
    out_dir.mkdir(parents=True, exist_ok=True)
    adb = [toolchain.adb_bin, "-s", serial]

    subprocess.run([*adb, "uninstall", package], capture_output=True, text=True, timeout=30)
    inst = subprocess.run([*adb, "install", "-r", "-g", str(apk_path)], capture_output=True, text=True, timeout=60)
    installed = inst.returncode == 0 and "Success" in inst.stdout
    if not installed:
        return AppRunSnapshot(
            label=label,
            apk_path=str(apk_path),
            installed=False,
            launched=False,
            seconds=round(time.monotonic() - t0, 2),
            notes=(inst.stdout + " " + inst.stderr).strip()[:200],
        )

    subprocess.run([*adb, "logcat", "-c"], capture_output=True, text=True, timeout=15)
    launch = subprocess.run(
        [*adb, "shell", "monkey", "-p", package, "-c", "android.intent.category.LAUNCHER", "1"],
        capture_output=True,
        text=True,
        timeout=30,
    )
    launched = launch.returncode == 0 and "No activities found" not in launch.stdout
    time.sleep(3.5)

    for cmd in post_launch_actions or []:
        subprocess.run([*adb, *cmd], capture_output=True, text=True, timeout=20)
        time.sleep(1.0)

    # Dump UI hierarchy XML & screenshot
    xml_remote = f"/sdcard/redexter_{label}.xml"
    png_remote = f"/sdcard/redexter_{label}.png"
    subprocess.run([*adb, "shell", "uiautomator", "dump", xml_remote], capture_output=True, text=True, timeout=30)
    xml_proc = subprocess.run([*adb, "shell", "cat", xml_remote], capture_output=True, text=True, timeout=20)
    xml_local = out_dir / f"{label}.xml"
    xml_local.write_text(xml_proc.stdout, encoding="utf-8")

    subprocess.run([*adb, "shell", "screencap", "-p", png_remote], capture_output=True, text=True, timeout=20)
    png_local = out_dir / f"{label}.png"
    subprocess.run([*adb, "pull", png_remote, str(png_local)], capture_output=True, text=True, timeout=20)

    logcat = subprocess.run([*adb, "logcat", "-d"], capture_output=True, text=True, timeout=30).stdout
    fatals = [
        ln.strip()
        for ln in logcat.splitlines()
        if "FATAL EXCEPTION" in ln or (package in ln and re.search(r"AndroidRuntime.*Exception|Error:", ln))
    ]
    (out_dir / f"{label}_logcat.txt").write_text("\n".join(logcat.splitlines()[-250:]), encoding="utf-8")

    subprocess.run([*adb, "shell", "am", "force-stop", package], capture_output=True, text=True, timeout=15)

    return AppRunSnapshot(
        label=label,
        apk_path=str(apk_path),
        installed=installed,
        launched=launched,
        fatal_exceptions=fatals[:20],
        visible_texts=_extract_visible_texts(xml_proc.stdout),
        ui_xml_path=str(xml_local),
        screenshot_path=str(png_local) if png_local.is_file() else "",
        seconds=round(time.monotonic() - t0, 2),
        notes="ok" if (installed and launched and not fatals) else "failed",
    )


def compare_apk_behavior(
    *,
    original_apk: Path,
    rebuilt_apk: Path,
    package: str,
    out_dir: Path,
    toolchain: Toolchain,
    post_launch_actions: list[list[str]] | None = None,
) -> BehaviorComparison:
    """Compare original vs rebuilt APK on dedicated redexter28 (emulator-5580)."""
    avd = verify_dedicated_emulator(toolchain)
    orig_snap = _run_single_apk(
        apk_path=original_apk,
        package=package,
        label="original",
        out_dir=out_dir,
        toolchain=toolchain,
        post_launch_actions=post_launch_actions,
    )
    reb_snap = _run_single_apk(
        apk_path=rebuilt_apk,
        package=package,
        label="rebuilt",
        out_dir=out_dir,
        toolchain=toolchain,
        post_launch_actions=post_launch_actions,
    )

    orig_set = set(orig_snap.visible_texts)
    reb_set = set(reb_snap.visible_texts)
    overlap = (len(orig_set & reb_set) / len(orig_set)) if orig_set else (1.0 if not reb_set else 0.0)

    launch_match = orig_snap.launched and reb_snap.launched
    zero_crashes = len(reb_snap.fatal_exceptions) == 0
    checks = {
        "rebuilt_installed": reb_snap.installed,
        "rebuilt_launched": reb_snap.launched,
        "zero_fatal_exceptions": zero_crashes,
        "ui_text_overlap_ge_80pct": overlap >= 0.8,
    }
    passed = all(checks.values()) and launch_match

    comp = BehaviorComparison(
        package=package,
        device_serial=REQUIRED_SERIAL,
        avd_name=avd,
        original=orig_snap,
        rebuilt=reb_snap,
        launch_match=launch_match,
        zero_crashes_rebuilt=zero_crashes,
        ui_text_overlap_ratio=round(overlap, 3),
        checks=checks,
        passed=passed,
    )
    (out_dir / "behavior_report.json").write_text(json.dumps(asdict(comp), indent=2) + "\n", encoding="utf-8")
    return comp
