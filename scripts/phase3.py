"""Create the private Phase 3 Colab job or validate its downloaded receipt."""
import json
from pathlib import Path
import re
import sys

from benchmarks.colab.inputs import digest, manifest

from scripts.prepare_phase2 import ROOT, job
from scripts.check_phase2 import check

REVISION = "a47804c01df8e4de45d9242f7c3e51b0b5284ff4"
PROTOCOL = "benchmarks/phase3/protocol.json"


def verify(path, revision=REVISION, protocol=PROTOCOL):
    report = check(path, revision, ROOT / protocol)
    for app in manifest(ROOT / protocol)["apps"]:
        for key, request in app["edits"].items():
            row = report["apps"][app["id"]]["variants"][key]
            if row.get("edit") != "passed":
                continue
            change = row["change"]
            expected_file = "smali/" + request["method"].split(";->")[0][1:] + ".smali"
            if "review" in request and change["line"] != request["review"]["source_line"]:
                raise ValueError("unexpected source line")
            if (row["token_edits"] != 1 or change["file"] != expected_file
                    or json.loads(change["before"]) != request["from"]
                    or json.loads(change["after"]) != request["to"]
                    or change["end"] - change["start"] != len(change["before"].encode())):
                raise ValueError("edit differs from protocol")
    return report


def summary(path, comparisons, revision=REVISION, protocol=PROTOCOL):
    report = verify(path, revision, protocol)
    results = {k: report[k] for k in ("revision", "manifest_sha256", "counts", "device")}
    results["receipt_sha256"] = digest(path)
    results["apps"] = {}
    measured = set()
    for name, info in report["apps"].items():
        arms = info["variants"]
        cov = info.get("coverage", {})
        record = {"coverage": {k: cov[k] for k in ("methods", "readable", "editable", "partial") if k in cov}}
        results["apps"][name] = record
        for key, row in arms.items():
            arm = {k: row[k] for k in ("status", "stage", "export", "edit", "sign", "payload",
                                      "redecode", "device", "error", "token_edits", "negative_for",
                                      "apk_sha256") if k in row}
            record[key] = arm
            if "dex" in row:
                arm["matches_direct"] = row["dex"] == arms["smali"].get("dex")
            if "change" in row and "apk_sha256" in row:
                trial = name + "/" + key
                arm["direct_comparison"] = comparisons[trial]
                measured.add(trial)
    if measured != comparisons.keys():
        raise ValueError("unexpected comparison")
    return results


def main(revision, protocol, phase):
    if len(sys.argv) == 1:
        dest = ROOT / "runs" / phase / "job.py"
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(job(revision, protocol))
        print(dest)
    elif sys.argv[1] == "--summary":
        print(json.dumps(summary(Path(sys.argv[2]), json.loads(Path(sys.argv[3]).read_bytes()), revision, protocol), indent=2))
    elif sys.argv[1] == "--compare":
        folder = sys.argv[2]
        if not re.fullmatch(r"/content/pilot-[a-zA-Z0-9_-]+", folder):
            raise ValueError("expected private pilot directory")
        print("import sys")
        print(f"sys.path.insert(0, {folder!r})")
        print((ROOT / "benchmarks/phase3/compare.py").read_text())
        print(f"compare(Path({folder!r}))")
    else:
        print(verify(Path(sys.argv[1]), revision, protocol)["counts"])


if __name__ == "__main__":
    main(REVISION, PROTOCOL, "phase3")
