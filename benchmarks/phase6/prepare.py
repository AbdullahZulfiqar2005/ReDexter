"""Verify archived APKs locally and prepare an allowlisted private transfer."""
import hashlib
import io

import json
from pathlib import Path
import zipfile

from benchmarks.colab.inputs import inspect_zip
from scripts.check_phase2 import check
from scripts.phase3 import ROOT
from scripts import phase3, phase5

GROUPS = {5: ("heading", "toy", "signboard"), 3: ("chess", "page", "timer")}


def cases():
    rows = []
    for phase, names in GROUPS.items():
        folder = ROOT / f"benchmarks/phase{phase}"
        pins = json.loads((folder / "results.json").read_bytes())
        for app in json.loads((folder / "protocol.json").read_bytes())["apps"]:
            name = app["id"]
            if name not in names:
                continue
            for arm in ("original", "package", "smali", "noop", *app["edits"]):
                info = pins["apps"][name][arm]
                sha = app["sha256"] if arm == "original" else info["apk_sha256"]
                rows.append(dict(app=name, phase=phase, arm=arm, package=app["package"],
                                 activity=app["activity"], sha256=sha))
    return rows


def prepare(dest):
    rows = cases()
    payloads = json.loads((ROOT / "benchmarks/phase6/payloads.json").read_bytes())
    with zipfile.ZipFile(dest, "x") as out:
        for phase, module in [(3, phase3), (5, phase5)]:
            archive = ROOT / f"runs/phase{phase}/private.zip"
            pins = json.loads((ROOT / f"benchmarks/phase{phase}/results.json").read_bytes())
            if hashlib.sha256(archive.read_bytes()).hexdigest() != pins["receipt_sha256"]:
                raise ValueError("receipt mismatch")
            check(archive, module.REVISION, ROOT / module.PROTOCOL)
            with zipfile.ZipFile(archive) as bundle:
                for row in rows:
                    if row["phase"] != phase:
                        continue
                    name = f"{row['app']}/{row['arm']}.apk"
                    data = bundle.read(name)
                    if hashlib.sha256(data).hexdigest() != row["sha256"]:
                        raise ValueError(name)
                    content = json.dumps(inspect_zip(io.BytesIO(data)), sort_keys=True).encode()
                    if hashlib.sha256(content).hexdigest() != payloads[name[:-4]]:
                        raise ValueError("payload drift")
                    out.writestr(name, data)
        out.writestr("cases.json", json.dumps(rows))


if __name__ == "__main__":
    dest = ROOT / "runs/phase6/cases.zip"
    dest.parent.mkdir(exist_ok=True, parents=True)
    prepare(dest)
    print(dest)
    with zipfile.ZipFile(dest.with_name("trial.zip"), "x") as archive:
        for name in ("boot.py", "run.py", "Observer.java", "AndroidManifest.xml", "build.sh", "launch.py"):
            archive.write(ROOT / "benchmarks/phase6" / name, "trial/" + name)
