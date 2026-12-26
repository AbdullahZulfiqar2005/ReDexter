"""Gradle build runner and checkpointing for Android projects."""

from __future__ import annotations

import shutil
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path

from redexter.config import Toolchain


@dataclass
class BuildResult:
    task: str
    exit_code: int
    seconds: float
    stdout: str
    stderr: str
    log_path: Path | None = None
    launcher: str = ""

    @property
    def ok(self) -> bool:
        return self.exit_code == 0

    @property
    def combined_output(self) -> str:
        return (self.stdout + "\n" + self.stderr).strip()

    def first_error_line(self) -> str:
        for line in self.combined_output.splitlines():
            s = line.strip()
            if s.startswith("> Task "):
                continue
            if "error:" in s or s.startswith("FAILURE:") or "Execution failed for task" in s:
                return s[:240]
        return "" if self.ok else "build_failed"


def resolve_gradle_launcher(project_dir: Path, toolchain: Toolchain) -> list[str]:
    gradlew = project_dir.resolve() / "gradlew"
    if gradlew.is_file():
        gradlew.chmod(gradlew.stat().st_mode | 0o111)
        return [str(gradlew)]
    if toolchain.gradle_bin:
        return [toolchain.gradle_bin]
    raise RuntimeError("No gradlew found in project and no system gradle on PATH.")


def ensure_local_properties(project_dir: Path, toolchain: Toolchain) -> None:
    if not toolchain.android_sdk:
        return
    lp = project_dir / "local.properties"
    if not lp.exists():
        lp.write_text(f"sdk.dir={toolchain.android_sdk}\n", encoding="utf-8")


def run_gradle_task(
    project_dir: Path,
    task: str,
    toolchain: Toolchain,
    log_path: Path | None = None,
    timeout: int = 300,
) -> BuildResult:
    launcher_cmd = resolve_gradle_launcher(project_dir, toolchain)
    cmd = [*launcher_cmd, task, "--console=plain", "--max-workers=2"]
    start = time.monotonic()
    try:
        proc = subprocess.run(
            cmd,
            cwd=project_dir,
            env=toolchain.build_env(),
            capture_output=True,
            text=True,
            timeout=timeout,
        )
        exit_code = proc.returncode
        stdout, stderr = proc.stdout, proc.stderr
    except subprocess.TimeoutExpired as exc:
        exit_code = 124
        stdout = exc.stdout.decode("utf-8", errors="replace") if isinstance(exc.stdout, bytes) else (exc.stdout or "")
        stderr = (exc.stderr.decode("utf-8", errors="replace") if isinstance(exc.stderr, bytes) else (exc.stderr or "")) + "\n[TIMEOUT]"
    elapsed = round(time.monotonic() - start, 2)

    if log_path is not None:
        log_path.parent.mkdir(parents=True, exist_ok=True)
        log_path.write_text(
            f"# CMD: {' '.join(cmd)}\n# EXIT_CODE: {exit_code}\n# SECONDS: {elapsed}\n\n"
            f"=== STDOUT ===\n{stdout}\n\n=== STDERR ===\n{stderr}\n",
            encoding="utf-8",
        )

    return BuildResult(
        task=task,
        exit_code=exit_code,
        seconds=elapsed,
        stdout=stdout,
        stderr=stderr,
        log_path=log_path,
        launcher=launcher_cmd[0],
    )


def save_checkpoint(src_dir: Path, checkpoint_dir: Path) -> Path:
    if checkpoint_dir.exists():
        shutil.rmtree(checkpoint_dir)
    shutil.copytree(
        src_dir,
        checkpoint_dir,
        ignore=shutil.ignore_patterns(".gradle", "build"),
    )
    return checkpoint_dir
