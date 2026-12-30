"""Run the frozen six-app transfer pilot in Colab without model calls."""
import fcntl
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import zipfile

from scripts import colab_rebuild as setup
from scripts.colab_batch import resumable
from scripts.diagnostic_overlap import overlap, prefix

ROOT = setup.ROOT
OUT = Path("/content/redexter-transfer")
MANIFEST = ROOT / "manifests/transfer_6.json"


def validate(pilot, development):
    seen = set(pilot["excluded_prefixes"])
    hashes = {row["sha256"] for row in development}
    if len(pilot["apps"]) != 6:
        raise ValueError("Expected the frozen six-app pilot")
    for app in pilot["apps"]:
        name, digest = app["package"], app["sha256"]
        if (not re.fullmatch(r"[A-Za-z0-9_]+(?:\.[A-Za-z0-9_]+)+", name)
                or not re.fullmatch("[0-9a-f]{64}", digest)
                or not isinstance(app["version_code"], int)
                or prefix(name) in seen or digest in hashes):
            raise ValueError(f"Invalid or overlapping input {name}")
        hashes.add(digest)
        seen.add(prefix(name))


def fetch(app):
    filename = f"{app['package']}_{app['version_code']}.apk"
    apk = setup.CACHE / filename
    if not apk.is_file() or setup.checksum(apk) != app["sha256"]:
        for repo in ("repo", "archive"):
            try:
                setup.download(f"https://f-droid.org/{repo}/{filename}", apk)
            except subprocess.CalledProcessError:
                continue
            if setup.checksum(apk) == app["sha256"]:
                break
        else:
            raise ValueError(f"Unavailable or wrong SHA-256 for {filename}")
    return apk


def run_pilot(out, pilot, experiment, build):
    snapshot = out / "summary.json"
    apps = pilot["apps"]
    rows = [dict(app_id=a["package"], package=a["package"], sha256=a["sha256"], status="pending")
            for a in apps]
    if snapshot.exists():
        old = json.loads(snapshot.read_text())
        if old["experiment"] != experiment or len(old["apps"]) != len(rows):
            raise ValueError("Experiment changed. Preserve existing results and use a new runtime.")
        for row, prior in zip(rows, old["apps"]):
            if any(row[k] != prior[k] for k in ("app_id", "sha256")):
                raise ValueError("Changed pilot input")
            if prior["status"] != "download_failed" and resumable(prior, out):
                row.update(prior)

    def save():
        done = sum("job" in r for r in rows)
        rebuilt = sum(r.get("clean_source_build") is True for r in rows)
        result = dict(experiment=experiment, enrolled=len(rows), completed=done,
                      rebuilt=rebuilt, behavioral_checks=0, apps=rows)
        temp = snapshot.with_suffix(".tmp")
        temp.write_text(json.dumps(result, indent=2))
        temp.replace(snapshot)
        print(f"Rebuilt {rebuilt}/{len(rows)} | completed {done}/{len(rows)}", flush=True)
        return result

    result = save()
    for row, app in zip(rows, apps):
        if row["status"] != "pending":
            continue
        print(row["app_id"], flush=True)
        try:
            apk = fetch(app)
        except (ValueError, OSError) as exc:
            row.update(status="download_failed", error=str(exc))
        else:
            report = build(apk)
            if (report["sha256"] != row["sha256"] or report["backend"] != "none"
                    or report["implementation"] != experiment["code"] or report["calls"]
                    or (report["clean_source_build"] and report["identity"]["package"] != app["package"])):
                raise ValueError("Pilot evidence mismatch")
            for key in ("status", "job", "resources_passed", "implementation", "backend",
                        "calls", "clean_source_build", "elapsed_seconds", "review_required",
                        "remaining_decompiler_stubs", "behavior", "error"):
                row[key] = report.get(key)
            if not resumable(row, out):
                raise ValueError("Incomplete report")
        result = save()
    return result


def export_reports(out, result):
    (out / "overlap.json").write_text(json.dumps(overlap(out), indent=2))
    with zipfile.ZipFile(out / "reports.zip", "w", zipfile.ZIP_DEFLATED) as archive:
        archive.write(MANIFEST, MANIFEST.name)
        for name in ("summary.json", "overlap.json"):
            archive.write(out / name, name)
        for row in result["apps"]:
            if "job" not in row:
                continue
            job = out / row["sha256"] / Path(row["job"]).name
            names = ["report.json", "deterministic.json", "exception.log", "clean-build.log"]
            if (job / "deterministic.json").exists():
                log = json.loads((job / "deterministic.json").read_text()).get("log")
                if log and re.fullmatch(r"compile-\d+\.log", log):
                    names.append(log)
            for name in names:
                if (job / name).is_file():
                    archive.write(job / name, (job / name).relative_to(out))


def main():
    if not Path("/content").is_dir() or not any(k.startswith("COLAB_") for k in os.environ):
        raise SystemExit("Colab only. No installations or builds started.")
    os.chdir(ROOT)
    pilot = json.loads(MANIFEST.read_text())
    validate(pilot, json.loads((ROOT / "manifests/development_25.json").read_text()))
    env_python = setup.CACHE / "env/bin/python"
    if Path(sys.executable) != env_python:
        setup.CACHE.mkdir(exist_ok=True)
        os.environ["PYTHONNOUSERSITE"] = "1"
        setup.java_tools()
        setup.android_sdk()
        if not env_python.exists():
            setup.run(sys.executable, "-m", "venv", "--without-pip", "--system-site-packages", setup.CACHE / "env")
        setup.run(env_python, "-m", "pip", "install", "-q", "tree-sitter==0.25.2", "tree-sitter-java==0.23.5")
        os.execv(env_python, [str(env_python), "-m", "scripts.colab_pilot"])

    from redexter.config import Toolchain
    from redexter.rebuild import fingerprint, rebuild
    OUT.mkdir(exist_ok=True)
    with (OUT / ".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        tc = Toolchain.discover()
        experiment = dict(code=fingerprint(), pilot=setup.checksum(MANIFEST), steps=0,
                          runner=setup.checksum(Path(__file__)), versions=tc.versions)
        result = run_pilot(OUT, pilot, experiment, lambda apk: rebuild(apk, OUT, tc, steps=0))
        export_reports(OUT, result)
        if result["completed"] < result["enrolled"]:
            print("Pilot incomplete. Re-run the cell in this runtime to retry missing downloads.")
        print(f"Reports in {OUT}/reports.zip. Source and APK artifacts remain under {OUT}.")


if __name__ == "__main__":
    main()
