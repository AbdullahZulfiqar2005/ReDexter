"""Toolchain discovery, workspace paths, and repair budget defaults."""

from __future__ import annotations

import os
import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path


DEFAULT_ROOT = Path(__file__).resolve().parent.parent


@dataclass
class RepairBudget:
    """Budget limits from Execution Plan §10."""

    max_attempts_per_method: int = 3
    max_proposals_per_app: int = 12
    max_wall_seconds: int = 30 * 60  # 30 minutes per arm


@dataclass
class Toolchain:
    """Resolved executables and SDK paths for ReDexter."""

    workspace_root: Path = DEFAULT_ROOT
    jadx_bin: str = ""
    apktool_bin: str = ""
    adb_bin: str = ""
    android_sdk: str = ""
    java_bin: str = ""
    gradle_bin: str = ""
    versions: dict[str, str] = field(default_factory=dict)

    @classmethod
    def discover(cls, workspace_root: Path | None = None) -> "Toolchain":
        root = (workspace_root or DEFAULT_ROOT).resolve()

        def find_bin(name: str, candidates: list[Path]) -> str:
            for c in candidates:
                if c.is_file() and os.access(c, os.X_OK):
                    return str(c)
            found = shutil.which(name)
            return found or ""

        sdk = (
            os.environ.get("ANDROID_HOME")
            or os.environ.get("ANDROID_SDK_ROOT")
            or ("/opt/android-sdk" if Path("/opt/android-sdk").is_dir() else "")
            or (str(Path.home() / "Android/Sdk") if (Path.home() / "Android/Sdk").is_dir() else "")
        )

        jadx_bin = find_bin("jadx", [root / "tools/jadx/bin/jadx"])
        apktool_bin = find_bin("apktool", [root / "tools/apktool/apktool"])
        adb_candidates = [Path(sdk) / "platform-tools/adb"] if sdk else []
        adb_bin = find_bin("adb", adb_candidates)
        java_bin = find_bin("java", [])
        gradle_bin = find_bin("gradle", [])

        tc = cls(
            workspace_root=root,
            jadx_bin=jadx_bin,
            apktool_bin=apktool_bin,
            adb_bin=adb_bin,
            android_sdk=sdk,
            java_bin=java_bin,
            gradle_bin=gradle_bin,
        )
        tc.versions = tc.probe_versions()
        return tc

    def probe_versions(self) -> dict[str, str]:
        def run_ver(cmd: list[str]) -> str:
            if not cmd or not cmd[0]:
                return "missing"
            try:
                res = subprocess.run(
                    cmd,
                    capture_output=True,
                    text=True,
                    timeout=15,
                )
                out = (res.stdout or res.stderr).strip()
                first_lines = [
                    ln.strip()
                    for ln in out.splitlines()
                    if ln.strip() and not set(ln.strip()) <= {"-", "="}
                ]
                return first_lines[0] if first_lines else "unknown"
            except Exception as exc:
                return f"error: {exc}"

        return {
            "java": run_ver([self.java_bin, "-version"]),
            "jadx": run_ver([self.jadx_bin, "--version"]),
            "apktool": run_ver([self.apktool_bin, "--version"]),
            "adb": run_ver([self.adb_bin, "--version"]),
            "gradle": run_ver([self.gradle_bin, "--version"]),
            "android_sdk": self.android_sdk or "missing",
        }

    def build_env(self) -> dict[str, str]:
        env = os.environ.copy()
        if self.android_sdk:
            env["ANDROID_HOME"] = self.android_sdk
            env["ANDROID_SDK_ROOT"] = self.android_sdk
            pt = str(Path(self.android_sdk) / "platform-tools")
            if pt not in env.get("PATH", ""):
                env["PATH"] = f"{pt}:{env.get('PATH', '')}"
        return env
