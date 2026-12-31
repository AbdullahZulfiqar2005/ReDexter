"""Check a private pilot receipt using Python only. Never execute or extract APKs."""
import csv
import hashlib
import io
import json
from pathlib import Path
import sys
import zipfile

from benchmarks.colab.inputs import digest, inspect_zip, manifest, unique
from benchmarks.colab.runner import enroll, summarize
from scripts.prepare_phase2 import FREEZE, PROTOCOL, ROOT


def require(value, label):
    if not value:
        raise ValueError(label)


def check(path, revision=FREEZE, protocol=ROOT / PROTOCOL):
    spec = manifest(protocol)
    enrolled = enroll(spec)
    pins = {a["id"]: a for a in spec["apps"]}
    with zipfile.ZipFile(path) as bundle:
        names = {"reports.zip", "sources.json"}
        with zipfile.ZipFile(io.BytesIO(bundle.read("reports.zip"))) as reports:
            require(sorted(reports.namelist()) == ["report.json", "summary.csv"], "report files")
            report = json.loads(reports.read("report.json"), object_pairs_hook=unique)
            rows = list(csv.DictReader(io.StringIO(reports.read("summary.csv").decode())))
        require(report["revision"] == revision and report["manifest_sha256"] == digest(protocol),
                "unexpected revision or protocol")
        apps = report["apps"]
        require(report["status"] == "finished" and apps.keys() == enrolled.keys(), "incomplete run")
        require(report["counts"] == summarize(apps), "counts")
        statuses = {}
        for name, expected in enrolled.items():
            info = apps[name]
            arms = info["variants"]
            require(arms.keys() == expected["variants"].keys(), name)
            require(all(info[k] == expected[k] for k in ("package", "version", "sha256")), name)
            pin = pins[name]
            badging = info["input"]["badging"]
            require(f"versionCode='{pin['code']}'" in badging[0]
                    and f"versionName='{pin['version']}'" in badging[0]
                    and f"sdkVersion:'{pin['min_sdk']}'" in badging
                    and f"targetSdkVersion:'{pin['target_sdk']}'" in badging, name)
            payload = None
            for arm in expected["variants"]:
                row = arms[arm]
                key = f"{name}/{arm}.apk"
                require(row.get("negative_for") == expected["variants"][arm].get("negative_for"), key)
                statuses[name, arm] = row["status"], row.get("stage", "")
                sha = info["sha256"] if arm == "original" else row.get("apk_sha256")
                if not sha:
                    require(row["status"] in ("blocked", "failed", "not_run"), key)
                    continue
                names.add(key)
                data = bundle.read(key)
                require(hashlib.sha256(data).hexdigest() == sha, key)
                dex, other = inspect_zip(io.BytesIO(data))
                if arm == "original":
                    payload = other
                    require(dex == info["input"]["dex"], key)
                else:
                    require(payload == other and dex == row["dex"], key)
                    require(row["sign"] == row["payload"] == "passed", key)
                    if arm == "package":
                        require(dex == info["input"]["dex"], key)
                    if arm == "noop" and row.get("redecode") == "passed":
                        require((dex == arms["smali"].get("dex")) == row["same_dex_as_direct"], key)
        require(sorted(bundle.namelist()) == sorted(names), "bundle inventory")
        require(len(rows) == len(statuses) and statuses == {
            (r["app"], r["variant"]): (r["status"], r["stage"]) for r in rows}, "CSV mismatch")
    return report


if __name__ == "__main__":
    print(check(Path(sys.argv[1]))["counts"])
