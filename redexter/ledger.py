"""CSV ledger management for manifests/apps.csv and results/runs.csv."""

from __future__ import annotations

import csv
import json
from dataclasses import asdict, dataclass
from pathlib import Path


APPS_COLUMNS = [
    "app_id",
    "package",
    "version_code",
    "apk_sha256",
    "source_commit",
    "license",
    "category",
    "split",
    "eligibility",
    "exclusion_reason",
]

RUNS_COLUMNS = [
    "run_id",
    "app_id",
    "arm",
    "toolchain_id",
    "stage",
    "first_error",
    "exit_code",
    "patch_count",
    "build",
    "boot",
    "checks_passed",
    "checks_total",
    "seconds",
    "tokens",
    "CCU",
    "log_path",
]


@dataclass
class AppRecord:
    app_id: str
    package: str
    version_code: str
    apk_sha256: str
    source_commit: str = ""
    license: str = ""
    category: str = ""
    split: str = "fixture"
    eligibility: str = "eligible"
    exclusion_reason: str = ""


@dataclass
class RunRecord:
    run_id: str
    app_id: str
    arm: str
    toolchain_id: str
    stage: str
    first_error: str
    exit_code: int
    patch_count: int = 0
    build: str = "fail"
    boot: str = "na"
    checks_passed: int = 0
    checks_total: int = 0
    seconds: float = 0.0
    tokens: int = 0
    CCU: float = 0.0
    log_path: str = ""


def ensure_csv(path: Path, columns: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists() or path.stat().st_size == 0:
        with path.open("w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=columns)
            writer.writeheader()


def append_app_record(path: Path, record: AppRecord) -> None:
    ensure_csv(path, APPS_COLUMNS)
    rows = read_csv(path)
    if any(r["app_id"] == record.app_id and r["apk_sha256"] == record.apk_sha256 for r in rows):
        return
    with path.open("a", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=APPS_COLUMNS)
        writer.writerow(asdict(record))


def append_run_record(path: Path, record: RunRecord) -> None:
    ensure_csv(path, RUNS_COLUMNS)
    with path.open("a", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=RUNS_COLUMNS)
        writer.writerow(asdict(record))


def read_csv(path: Path) -> list[dict[str, str]]:
    if not path.exists():
        return []
    with path.open("r", newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def save_toolchain_manifest(path: Path, versions: dict[str, str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(versions, indent=2, sort_keys=True) + "\n", encoding="utf-8")
