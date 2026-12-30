"""Recompute the morning report's CSV from the private archives. Python 3.10+, no builds.
Run from the project root with python3 docs/research/audit.py > /tmp/check.csv.
Reads trusted local experiment files only. No APK extraction to disk or execution.
"""
import csv
import hashlib
import json
from pathlib import Path
import re
import struct
import sys
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[2]


def read(path):
    return json.loads(path.read_text())


def verify(path, digest):
    if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
        raise ValueError(f"Hash mismatch for {path}")


def classes(data):
    # Standard DEX class_defs and class_data_item, only for the pinned v4 inputs.
    if data[:4] != b"dex\n" or int(data[4:7]) > 40:
        raise ValueError("Unexpected DEX format")
    def uint(i):
        return struct.unpack_from("<I", data, i)[0]

    def uleb():
        nonlocal pos
        val = 0
        for shift in range(0, 35, 7):
            b = data[pos]
            pos += 1
            val |= (b & 127) << shift
            if b < 128:
                return val
        raise ValueError("bad uleb")

    for i in range(uint(96)):
        entry = uint(100) + 32 * i
        name_idx = uint(uint(68) + 4 * uint(entry))
        pos = uint(uint(60) + 4 * name_idx)
        uleb()
        descriptor = data[pos:data.index(b"\0", pos)]
        pos = uint(entry + 24)
        count = 0
        if pos:
            sf, inf, dm, vm = (uleb() for _ in range(4))
            for _ in range(sf + inf):
                uleb()
                uleb()
            for _ in range(dm + vm):
                uleb()
                uleb()
                count += uleb() != 0
        yield descriptor, count


def inventory(apk):
    with ZipFile(apk) as z:
        owners = {}
        repeated = set()
        for name in z.namelist():
            if re.fullmatch(r"classes\d*\.dex", name):
                for owner, count in classes(z.read(name)):
                    if owner in owners:
                        repeated.add(owner)
                    owners[owner] = max(owners.get(owner, 0), count)
        assets = {k: hashlib.sha256(z.read(k)).digest() for k in z.namelist()
                  if k.startswith("assets/") and not k.endswith("/")}
        return owners, assets, repeated


def analyze(group, base, manifest):
    apps = {m["sha256"]: m for m in manifest}
    summary = read(base / "summary.json")
    if len(summary["apps"]) != len(apps) or set(apps) != {a["sha256"] for a in summary["apps"]}:
        raise ValueError("Cohort changed")
    for a in summary["apps"]:
        sha = a["sha256"]
        app = apps[sha]
        job = base / sha / Path(a["job"]).name
        report = read(job / "report.json")
        for key in ("status", "clean_source_build", "implementation", "sha256", "calls"):
            if a[key] != report[key]:
                raise ValueError(key)
        profile = report["profile"]
        row = dict(group=group, app=a["app_id"], sha256=sha, package=report["package"],
                   status=a["status"], seconds=report["elapsed_seconds"], calls=report["calls"],
                   resources=int(report["resources_passed"]), clean=int(report["clean_source_build"]),
                   review=report.get("review_required"), behavior=report["behavior"],
                   raw_java_files=profile["java_files"], short_names=profile["short_class_names"],
                   kotlin_marker=int(profile["kotlin_markers"]), native_paths=len(profile["native_libraries"]),
                   after_pruning=report["dependencies"]["files_after"])
        if report["resources_passed"]:
            last = read(job / "deterministic.json")
            lines = (job / last["log"]).read_text(errors="replace").splitlines()
            errors = [(x.split(": error: ")[0], snippet.strip())
                      for x, snippet in zip(lines, lines[1:]) if ".java:" in x and ": error: " in x]
            unknown = {x: y for x, y in errors if "??" in y}
            row.update(initial_errors=report["builds"][1]["errors"], retained_errors=last["errors"],
                       log_diagnostics=len(errors), unknown_type_lines=len(unknown),
                       unknown_diagnostics=sum("??" in y for x, y in errors),
                       bare_unknown=sum(bool(re.fullmatch(r"(?:final )?\?\?\s+[\w$]+;", y))
                                        for y in unknown.values()))
        if group == "development4":
            original = ROOT / app["apk"]
            verify(original, sha)
            orig, assets, repeated = inventory(original)
            if repeated:
                raise ValueError("Repeated original definition")
            row.update(classes=len(orig), coded_classes=sum(n > 0 for n in orig.values()),
                       methods=sum(orig.values()), over256=sum(n > 256 for n in orig.values()),
                       over256_methods=sum(n for n in orig.values() if n > 256))
            if report["clean_source_build"]:
                verify(job / "source.zip", report["source_sha256"])
                verify(job / "rebuilt.apk", report["apk_sha256"])
                if "BUILD SUCCESSFUL" not in (job / "clean-build.log").read_text(errors="replace"):
                    raise ValueError("No clean build log")
                new, after, repeated = inventory(job / "rebuilt.apk")
                prefix = ("L" + report["package"].replace(".", "/") + "/").encode()
                local = {k for k in orig if k.startswith(prefix) and orig[k]}
                names = {n for kind, items in profile["components"].items()
                         if kind != "activity-alias" for n in items if n}
                components = {("L" + ((report["package"] + n) if n.startswith(".") else
                              (report["package"] + "." + n) if "." not in n else n).replace(".", "/")
                              + ";").encode() for n in names} & set(orig)
                with ZipFile(job / "source.zip") as z:
                    java = [z.read(x) for x in z.namelist() if x.endswith(".java")]
                row.update(repeated_descriptors=len(repeated), repeated_with_code=sum(new[k]>0 for k in repeated),
                           repeated_names="|".join(k.decode(errors="replace") for k in sorted(repeated)),
                           export_java=len(java), stub_markers=sum(f.count(b"Method not decompiled:") for f in java),
                           jadx_warnings=sum(f.count(b"JADX WARN") for f in java),
                           package_owners=len(local), absent_package_owners=len(local - new.keys()),
                           component_owners=len(components), absent_component_owners=len(components - new.keys()),
                           original_assets=len(assets), absent_assets=len(assets.keys()-after.keys()),
                           changed_assets=sum(after[k] != assets[k] for k in after.keys() & assets.keys()))
        yield row


if __name__ == "__main__":
    rows = list(analyze("development4", ROOT / "runs/colab-results-v4", read(ROOT / "manifests/development_25.json")))
    rows += list(analyze("transfer", ROOT / "runs/transfer-6", read(ROOT / "manifests/transfer_6.json")["apps"]))
    writer = csv.DictWriter(sys.stdout, lineterminator="\n", fieldnames=list(dict.fromkeys(k for row in rows for k in row)))
    writer.writeheader()
    writer.writerows(rows)
