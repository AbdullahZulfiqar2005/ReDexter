"""Validate enrollment and summarize a frozen, private Phase 8 Colab build report."""
import argparse
import csv
from hashlib import sha256
import json
from pathlib import Path
import re

from benchmarks.colab.inputs import digest, manifest, unique

ROOT = Path(__file__).resolve().parents[2]
REV = "f2aaaa9fd81381bb4b4b1db385c34111e6bf54a4"
N = 25
ARMS = ("original", "package", "smali", "noop", "request")


def history():
    seen = {k: set() for k in ("package", "family", "sha256", "apk")}

    def collect(value):
        if isinstance(value, list):
            for item in value:
                collect(item)
        if isinstance(value, dict):
            for key, item in value.items():
                if key == "apk_sha256":
                    key = "sha256"
                if key in seen and isinstance(item, str):
                    seen[key].add(item.strip().casefold())
                elif isinstance(item, (dict, list)):
                    collect(item)

    with (ROOT / "manifests/apps.csv").open() as source:
        collect(list(csv.DictReader(source)))
    for path in [*sorted((ROOT / "manifests").glob("*.json")),
                 *sorted((ROOT / "benchmarks").glob("phase[235]/protocol.json")),
                 ROOT / "benchmarks/colab/owned.json"]:
        collect(json.loads(path.read_bytes()))
    return seen


def rank(package):
    return sha256(("redexter-phase8-v1/" + package).encode()).hexdigest()


def validate(path):
    spec = manifest(path)
    apps = spec["apps"]
    if len(apps) != N or spec.get("compiler") != REV:
        raise ValueError("need 25 apps and the frozen compiler")
    if not re.fullmatch("[0-9a-f]{64}", spec.get("index_sha256", "")):
        raise ValueError("missing F-Droid index digest")
    seen = history()
    for i, app in enumerate(apps):
        for field, values in seen.items():
            value = app[field].strip().casefold()
            if value in values:
                raise ValueError(f"prior or repeated {field} at {app['id']}")
            values.add(value)
        if not all(app.get(k) for k in ("scenario", "min_sdk", "abi", "dex_files", "code")):
            raise ValueError("missing scenario or APK metadata")
        if not isinstance(app["dex_files"], list):
            raise ValueError("expected DEX file list")
        if len(app.get("steps", [])) < 2:
            raise ValueError("need at least two actions")
        edits = app["edits"]
        if set(edits) != ({"request", "wrong"} if i == 0 else {"request"}):
            raise ValueError("one request per app and one wrong control on app one")
        target = edits["request"]
        for key, edit in edits.items():
            if ("review" in edit or edit["dex"] not in app["dex_files"]
                    or not isinstance(edit["from"], str)):
                raise ValueError("first attempt requires an unreviewed string target")
            if key == "wrong":
                if (edit.get("negative_for") != "request" or edit["to"] == target["to"]
                        or any(edit[k] != target[k] for k in ("method", "dex", "from"))):
                    raise ValueError("wrong control must change the same target differently")
            elif "negative_for" in edit:
                raise ValueError("request cannot be negative")
            suffix = " [W8]" if key == "wrong" else " [R8]"
            if not edit["from"].strip() or edit["to"] != edit["from"] + suffix:
                raise ValueError("unexpected replacement")
            pairs = list(zip(app["baseline"], edit["expected"], strict=True))
            if not any(set(a) & set(b) for a, b in pairs):
                raise ValueError("missing unchanged observation")
            if not any(set(a) - set(b) and set(b) - set(a) for a, b in pairs):
                raise ValueError("missing visible replacement")
        if i == 0 and all(set(a) == set(b) for a, b in
                          zip(target["expected"], edits["wrong"]["expected"], strict=True)):
            raise ValueError("indistinguishable control")
    ranks = [rank(app["package"]) for app in apps]
    if ranks != sorted(ranks):
        raise ValueError("wrong enrollment order")
    return apps


def score(path, report, pin):
    apps = validate(path)
    if digest(path) != pin or report["manifest_sha256"] != pin or report["revision"] != REV:
        raise ValueError("manifest or revision mismatch")
    if report["apps"].keys() != {a["id"] for a in apps}:
        raise ValueError("cohort mismatch")
    counts = dict.fromkeys(("inspected", "noop_exact", "edit_export", "package_signed_payload",
                            "smali_signed_payload", "noop_signed_payload", "request_signed_payload",
                            "request_strict", "all_controls_and_request_strict",
                            "wrong_signed_payload"), 0)
    for app in apps:
        row = report["apps"][app["id"]]
        variants = row["variants"]
        if (any(row[k] != app[k] for k in ("package", "sha256", "version"))
                or variants.keys() != set(ARMS) | set(app["edits"])):
            raise ValueError("identity or variant mismatch")

        def passed(name, *keys):
            return all(variants[name].get(k) == "passed" for k in keys)

        def built(name):
            return (passed(name, "package", "sign", "payload")
                    and (name == "package" or passed(name, "assembly"))
                    and bool(re.fullmatch("[0-9a-f]{64}", variants[name].get("apk_sha256", ""))))

        inspected = passed("original", "inspect")
        noop = passed("noop", "export") and variants["noop"].get("token_edits") == 0
        edited = passed("request", "edit", "export") and variants["request"].get("token_edits") == 1
        counts["inspected"] += inspected
        counts["noop_exact"] += noop
        counts["edit_export"] += edited
        for name in variants:
            if name != "original":
                counts[name + "_signed_payload"] += built(name)
        strict = edited and built("request") and passed("request", "redecode")
        counts["request_strict"] += strict
        counts["all_controls_and_request_strict"] += (
            strict and inspected and noop and built("package") and
            all(built(n) and passed(n, "redecode") for n in ("smali", "noop")))
    return dict(enrolled=N, negative_controls=1, manifest_sha256=pin,
                checkpoint=report["status"], counts=counts, runtime="unscored")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("manifest", type=Path)
    cli.add_argument("--report", type=Path)
    cli.add_argument("--pin")
    args = cli.parse_args()
    if args.report:
        result = score(args.manifest, json.loads(args.report.read_bytes(), object_pairs_hook=unique), args.pin)
    else:
        result = dict(enrolled=len(validate(args.manifest)), manifest_sha256=digest(args.manifest))
    print(json.dumps(result, indent=2))
