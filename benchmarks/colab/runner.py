"""Checkpoint every benchmark arm and continue after unsupported inputs."""
import csv
import json
import shutil
import time
import zipfile

from redexter.rsmali.tree import Tree, create_tree, inventory
from .inputs import Blocked, digest
from .translation import coverage, export


def summarize(apps):
    counts = dict(enrolled=len(apps), original_observed=0, exact_noop_text=0,
                  noop_builds=0, noop_behavior=0, requested_edits=0, edited_builds=0,
                  edited_behavior=0, blocked_edits=0, negative_controls=0, negatives_rejected=0)
    for info in apps.values():
        arms = info["variants"]
        counts["original_observed"] += arms["original"]["status"] == "passed"
        counts["exact_noop_text"] += arms["noop"].get("export") == "passed"
        counts["noop_builds"] += arms["noop"].get("redecode") == "passed"
        counts["noop_behavior"] += arms["noop"]["status"] == "passed"
        for key, row in arms.items():
            if key in ("original", "package", "smali", "noop"):
                continue
            if "negative_for" in row:
                counts["negative_controls"] += 1
                counts["negatives_rejected"] += row["status"] == "passed"
            else:
                counts["requested_edits"] += 1
                counts["edited_builds"] += row.get("redecode") == "passed"
                counts["edited_behavior"] += (row["status"] == "passed" and
                                              arms["original"]["status"] == "passed" and
                                              arms["noop"]["status"] == "passed")
                counts["blocked_edits"] += row.get("edit") == "blocked"
    return counts


def save(out, report):
    report["counts"] = summarize(report["apps"])
    temporary = out / "checkpoint.tmp"
    temporary.write_text(json.dumps(report, indent=2) + "\n")
    temporary.replace(out / "report.json")
    with (out / "summary.csv").open("w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["app", "variant", "status", "stage", "signed", "device",
                         "methods", "readable", "editable", "token_edits", "seconds"])
        for name, app in report["apps"].items():
            counts = app.get("coverage", {})
            for arm, row in app["variants"].items():
                writer.writerow([name, arm, row["status"], row.get("stage"), row.get("sign"),
                                 row.get("device", "not_run"), counts.get("methods"),
                                 counts.get("readable"), counts.get("editable"),
                                 row.get("token_edits"), row.get("seconds")])
    with zipfile.ZipFile(out / "reports.tmp", "w", zipfile.ZIP_DEFLATED) as z:
        for name in ("report.json", "summary.csv"):
            z.write(out / name, name)
    (out / "reports.tmp").replace(out / "reports.zip")


def enroll(spec):
    results = {}
    for app in spec["apps"]:
        variants = {key: {"status": "not_run"} for key in ("original", "package", "smali", "noop")}
        for key, edit in app.get("edits", {}).items():
            variants[key] = {"status": "not_run"}
            if "negative_for" in edit:
                variants[key]["negative_for"] = edit["negative_for"]
        results[app["id"]] = {"sha256": app["sha256"], "package": app["package"],
                              "version": app["version"], "variants": variants}
    return results


def same_files(first, second):
    layout = inventory(first)
    return layout == inventory(second) and all(
        digest(first / n) == digest(second / n) for n in layout[1])


def run_app(android, device, reason, app, inputs, out, report, retain=False):
    app_id = app["id"]
    results = report["apps"][app_id]
    base = out / app_id
    base.mkdir()
    android.log = base / "tools.log"
    source = base / "decoded"
    workspace = base / "project"
    apk = inputs / app["apk"]
    tree = meta = None
    edits = app.get("edits", {})
    for name, record in results["variants"].items():
        start = time.monotonic()
        work = base / name
        work.mkdir()
        record.update(status="running", device="not_run")

        def stage(key):
            if "stage" in record:
                record[record["stage"]] = "passed"
            record["stage"] = key
            record[key] = "running"
            print(f"{app_id} / {name} / {key}", flush=True)

        try:
            if name == "original":
                stage("inspect")
                meta = android.inspect(apk, app)
                results["input"] = {k: v for k, v in meta.items() if k != "payload"}
                results["input"]["preserved_entries"] = len(meta["payload"])
                results["input"]["resource_hashes"] = {
                    k: h for k, h in meta["payload"].items()
                    if k in ("AndroidManifest.xml", "resources.arsc")}
                final = apk
            else:
                stage("preconditions")
                if not meta:
                    raise Blocked("input inspection did not pass")
                paths = {}
                if name != "package":
                    if name == "smali":
                        stage("decode")
                        android.decode(apk, meta, source)
                    elif results["variants"]["smali"].get("decode") != "passed":
                        raise Blocked("disassembly unavailable")
                    src = source
                    if name != "smali":
                        if name == "noop":
                            stage("import")
                            create_tree(source, workspace)
                            tree = Tree(workspace)
                            stage("coverage")
                            results["coverage"] = coverage(tree)
                        elif results["variants"]["noop"].get("export") != "passed":
                            raise Blocked("no verified no-op export")
                        request = None
                        if name in edits:
                            request = {k: edits[name][k] for k in ("method", "dex", "from", "to")}
                            if "review" in edits[name]:
                                request["review"] = edits[name]["review"]
                        stage("edit" if request else "export")
                        src = work / "export"
                        record.update(export(source, tree, src, request))
                        if request:
                            record["export"] = "passed"
                    stage("assembly")
                    paths = android.assemble(src, meta, work)
                stage("package")
                final, hashes = android.package(apk, meta, paths, work, stage)
                record.update(hashes)
                if paths:
                    stage("redecode")
                    check = work / "comparison"
                    check.mkdir()
                    android.decode(final, meta, check / "smali")
                    if not same_files(src, check / "smali"):
                        raise ValueError("reassembled disassembly differs from intended Smali")
                    if name == "noop":
                        record["same_dex_as_direct"] = hashes["dex"] == results["variants"]["smali"].get("dex")
            stage("device_check")
            if device is None or not app.get("steps"):
                record["device"] = "blocked" if app.get("steps") else "not_run"
                record["device_reason"] = reason or "no UI protocol"
                record["device_check"] = record["device"]
                record["status"] = "build_only"
            else:
                record["device"] = "running"
                edit = edits.get(name, {})
                reject = edits[edit["negative_for"]]["expected"] if "negative_for" in edit else None
                record["observations"] = []
                device.test(final, app, work, stage, edit.get("expected", app["baseline"]),
                            reject, record["observations"])
                record[record["stage"]] = "passed"
                record.update(status="passed", device="passed")
        except Exception as exc:
            state = "blocked" if isinstance(exc, Blocked) else "failed"
            record[record["stage"]] = state
            if record["device"] == "running":
                record["device"] = state
            record.update(status=state, error=str(exc)[:500])
        finally:
            record["seconds"] = round(time.monotonic() - start, 2)
            save(out, report)
            if not retain:
                for part in work.iterdir():
                    if part.is_dir():
                        shutil.rmtree(part)
                    elif part.suffix != ".apk":
                        part.unlink()
    if not retain:
        for path in (source, workspace):
            if path.exists():
                shutil.rmtree(path)
        for file in base.glob("*.dex"):
            file.unlink()
