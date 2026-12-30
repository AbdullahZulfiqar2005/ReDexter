"""Run the same one-APK command sequentially and preserve all 25 outcomes."""
import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]


def summary(rows):
    successes = sum(r.get("clean_source_build") is True for r in rows)
    return dict(enrolled=len(rows), rebuilt=successes, target_90_percent_met=10 * successes >= 9 * len(rows),
                behavioral_checks=sum(r.get("behavior") in ("passed", "failed") for r in rows),
                apps=rows)


def identity(args, manifest):
    # This runner starts before the isolated environment or tree-sitter exists.
    code = hashlib.sha256()
    paths = sorted((ROOT / "redexter").rglob("*.py")) + [
        ROOT / f for f in ("scripts/colab_batch.py", "scripts/agent_reply.py",
                           "scripts/colab_rebuild.py", "notebooks/worker.py",
                           "fixtures/Counter/gradle/wrapper/gradle-wrapper.properties")]
    for path in paths:
        code.update(str(path.relative_to(ROOT)).encode())
        code.update(path.read_bytes())
    return dict(code=code.hexdigest(), backend=args.backend, preflight=args.preflight,
                model=os.getenv("REDEXTER_AGENT_LABEL", "antigravity-unspecified")
                if args.backend == "antigravity" else [os.getenv("REDEXTER_MODEL"), os.getenv("REDEXTER_REVISION")],
                cohort=hashlib.sha256(json.dumps(manifest, sort_keys=True).encode()).hexdigest())


def resumable(row, out):
    status = row["status"]
    if status in ("pending", "running", "interrupted", "setup_failed") or status.startswith("antigravity_"):
        return False
    directory = out / row["sha256"]
    job = Path(row["job"]).name
    if not job.startswith("attempt-"):
        raise ValueError("Missing attempt ID")
    attempt = directory / job
    report = json.loads((attempt / "report.json").read_text())
    for key in ("sha256", "status", "implementation", "clean_source_build", "backend"):
        if report.get(key) != row.get(key):
            raise ValueError(f"Resume evidence mismatch for {row['app_id']}: {key}")
    if report["clean_source_build"]:
        for name, key in (("source.zip", "source_sha256"), ("rebuilt.apk", "apk_sha256")):
            if hashlib.sha256((attempt / name).read_bytes()).hexdigest() != report[key]:
                raise ValueError(f"Resume artifact mismatch for {row['app_id']}: {name}")
        if not (attempt / "clean-build.log").is_file():
            raise ValueError("Missing clean build log")
    return True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=Path("/content/redexter-results-v4"))
    parser.add_argument("--backend", choices=["qwen", "antigravity"], default="qwen")
    parser.add_argument("--preflight", action="store_true", help="Check resources only for the 17 previously blocked apps")
    parser.add_argument("--resume", action="store_true", help="Keep verified completed attempts from this exact experiment")
    args = parser.parse_args()
    if not Path("/content").is_dir():
        parser.error("Run in Colab")
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    manifest = json.loads((ROOT / "manifests/development_25.json").read_text())
    if len(manifest) != 25 or len({r["sha256"] for r in manifest}) != 25:
        raise ValueError("Expected 25 distinct APKs")
    if args.preflight:
        ids = set(json.loads((ROOT / "manifests/iteration2_preflight.json").read_text()))
        manifest = [r for r in manifest if r["app_id"] in ids]
        if len(manifest) != 17:
            raise ValueError("Expected 17 preflight apps")
        out = out / "preflight"
        out.mkdir(exist_ok=True)
    with (out / ".batch.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return run_batch(args, out, manifest)


def run_batch(args, out, manifest):
    experiment = identity(args, manifest)
    rows = [dict(app_id=r["app_id"], sha256=r["sha256"], status="pending") for r in manifest]

    snapshot = out / "summary.json"
    if snapshot.exists():
        if not args.resume:
            raise ValueError("Results exist. Use --resume or a fresh output directory.")
        previous = json.loads(snapshot.read_text())
        if previous.get("experiment") != experiment or len(previous["apps"]) != len(rows):
            raise ValueError("Different implementation, cohort or backend. Use a fresh output directory.")
        for row, old in zip(rows, previous["apps"]):
            if row["sha256"] != old["sha256"] or row["app_id"] != old["app_id"]:
                raise ValueError("Resume manifest mismatch")
            if resumable(old, out):
                row.update(old)

    def save(paused=False):
        if args.preflight:
            result = dict(enrolled=len(rows), resources_passed=sum(r["status"] == "resources_passed" for r in rows),
                          apps=rows)
        else:
            result = summary(rows)
        result.update(experiment=experiment, paused=paused)
        temp = out / "summary.tmp"
        temp.write_text(json.dumps(result, indent=2))
        temp.replace(out / "summary.json")
        return result

    totals = save()
    # Iteration 3's 17 failures and the suspect Gurgle build come first.
    # Queue order only. Never transfer prior success flags across revisions.
    first = ["bouncy_pinball", "privacyfriendlytapemeasure", "pf_2048",
             "privacyfriendlyintervaltimer", "lexica", "privacyfriendlynotes", "gurgle",
             "vanilla", "opencamera", "tsukanov_counter", "org_solovyev_android_calculator",
             "simple_flashlight", "deskclock", "it_feio_android_omninotes_foss", "notepad",
             "suntimeswidget", "activitydiary", "opencalculator"]
    queue = list(zip(manifest, rows))
    if args.backend == "antigravity" and not args.preflight:
        queue.sort(key=lambda pair: first.index(pair[0]["app_id"]) if pair[0]["app_id"] in first else len(first))
    for source, row in queue:
        if row["status"] != "pending":
            continue
        latest = out / source["sha256"] / "latest.json"
        old = latest.stat().st_mtime_ns if latest.exists() else None
        proc = subprocess.run([sys.executable, str(ROOT / "scripts/colab_rebuild.py"),
                               str(ROOT / source["apk"]), "--out", str(out), "--backend", args.backend,
                               *(["--resources-only"] if args.preflight else [])])
        row.update(exit_code=proc.returncode, status="setup_failed" if proc.returncode == 2 else "interrupted")
        if latest.exists() and latest.stat().st_mtime_ns != old:
            report = json.loads(latest.read_text())
            if report["sha256"] == source["sha256"]:
                for key in ("status", "job", "resources_passed", "backend", "implementation", "calls", "replayed", "clean_source_build",
                            "behavior", "elapsed_seconds", "review_required", "remaining_decompiler_stubs", "error"):
                    row[key] = report.get(key)
        if row["status"].startswith("antigravity_") or proc.returncode < 0:
            save(paused=True)
            print(f"Batch paused at {row['app_id']} ({row['status']}). Restore the connection and use --resume.")
            return 3
        totals = save()
    if args.preflight:
        print(f"Resources passed {totals['resources_passed']}/{len(rows)}. See {out}/summary.json")
        return 0 if totals["resources_passed"] == len(rows) else 1
    print(f"Rebuilt {totals['rebuilt']}/{len(rows)}. See {out}/summary.json")
    return 0 if totals["target_90_percent_met"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
