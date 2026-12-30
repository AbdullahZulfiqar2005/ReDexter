"""Stage 0: Untouched APK extraction (SHA-256, JADX Gradle export, Apktool decode)."""

from __future__ import annotations

import hashlib
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

from redexter.config import Toolchain
from redexter.stages.builder import BuildResult, run_gradle_task


@dataclass
class ExtractionResult:
    apk_path: Path
    sha256: str
    run_dir: Path
    raw_dir: Path
    decoded_dir: Path
    raw_build: BuildResult | None = None


def compute_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def extract_apk(
    apk_path: Path,
    run_dir: Path,
    toolchain: Toolchain,
    attempt_raw_build: bool = True,
    force: bool = False,
) -> ExtractionResult:
    apk_path = apk_path.resolve()
    run_dir = run_dir.resolve()
    run_dir.mkdir(parents=True, exist_ok=True)

    sha256 = compute_sha256(apk_path)
    (run_dir / "input.sha256").write_text(f"{sha256}  {apk_path.name}\n", encoding="utf-8")

    raw_dir = run_dir / "raw"
    decoded_dir = run_dir / "decoded"

    if force and raw_dir.exists():
        shutil.rmtree(raw_dir)
    if not raw_dir.exists():
        if not toolchain.jadx_bin:
            raise RuntimeError("jadx executable not found.")
        jadx_log = run_dir / "jadx_export.log"
        proc = subprocess.run(
            [toolchain.jadx_bin, "--export-gradle", "-d", str(raw_dir), str(apk_path)],
            capture_output=True,
            text=True,
            env=toolchain.build_env(), timeout=1200, errors="replace",
        )
        jadx_log.write_text(
            f"# EXIT_CODE: {proc.returncode}\n=== STDOUT ===\n{proc.stdout}\n=== STDERR ===\n{proc.stderr}\n",
            encoding="utf-8",
        )

        # JADX can return a partial but usable export on method-level failures.
        if not (raw_dir / "app/src/main/AndroidManifest.xml").is_file():
            raise RuntimeError(f"JADX did not export an Android project. See {jadx_log}")

    if force and decoded_dir.exists():
        shutil.rmtree(decoded_dir)
    if not decoded_dir.exists():
        if not toolchain.apktool_bin:
            raise RuntimeError("apktool executable not found.")
        apktool_log = run_dir / "apktool_decode.log"
        proc = subprocess.run(
            [toolchain.apktool_bin, "d", str(apk_path), "-o", str(decoded_dir)],
            capture_output=True,
            text=True,
            env=toolchain.build_env(), timeout=1200, errors="replace",
        )
        apktool_log.write_text(
            f"# EXIT_CODE: {proc.returncode}\n=== STDOUT ===\n{proc.stdout}\n=== STDERR ===\n{proc.stderr}\n",
            encoding="utf-8",
        )
        if proc.returncode != 0:
            raise RuntimeError(f"apktool decode failed (exit {proc.returncode}). See {apktool_log}")

    raw_build: BuildResult | None = None
    if attempt_raw_build and raw_dir.exists():
        # Run untouched raw export build without modifying raw/
        raw_build = run_gradle_task(
            project_dir=raw_dir,
            task="assembleDebug",
            toolchain=toolchain,
            log_path=run_dir / "raw_build.log",
        )

    return ExtractionResult(
        apk_path=apk_path,
        sha256=sha256,
        run_dir=run_dir,
        raw_dir=raw_dir,
        decoded_dir=decoded_dir,
        raw_build=raw_build,
    )
