"""Make a private one-cell Colab notebook from the two verified local fixtures."""
import argparse
from base64 import b64encode
from hashlib import sha256
import io
import json
from pathlib import Path
import subprocess
import zipfile

from benchmarks.colab.inputs import digest, manifest

ROOT = Path(__file__).resolve().parents[1]
OWNED = ROOT / "benchmarks/colab/owned.json"


def make(inputs, dest, revision):
    spec = manifest(OWNED)
    files = [ROOT / "benchmarks/__init__.py", ROOT / "redexter/__init__.py"]
    for folder in ("benchmarks/colab", "redexter/rsmali"):
        files.extend(sorted((ROOT / folder).glob("*.py")))
    archive = io.BytesIO()
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as z:
        for path in files:
            z.write(path, path.relative_to(ROOT))
        z.write(OWNED, "inputs/manifest.json")
        for entry in spec["apps"]:
            path = inputs[entry["id"]]
            if path.is_symlink() or digest(path) != entry["sha256"]:
                raise ValueError("wrong original APK for " + entry["id"])
            z.write(path, "inputs/" + entry["apk"])
    blob = archive.getvalue()
    cell = f'''#@title ReDexter Phase 1 · run the two owned fixtures
import base64, hashlib, io, os, pathlib, subprocess, sys, tempfile, zipfile
from google.colab import files
payload = base64.b64decode("{b64encode(blob).decode()}")
if hashlib.sha256(payload).hexdigest() != "{sha256(blob).hexdigest()}":
    raise ValueError("Transfer damaged")
folder = pathlib.Path(tempfile.mkdtemp(prefix="redexter-", dir="/content"))
with zipfile.ZipFile(io.BytesIO(payload)) as z:
    z.extractall(folder)
print("Private run directory:", folder)
job = subprocess.run([sys.executable, "-u", "-m", "benchmarks.colab", "inputs/manifest.json",
                      "--setup", "--out", "results"], cwd=folder,
                     env=dict(os.environ, REDEXTER_REVISION="{revision}"))
report = folder / "results/reports.zip"
if report.is_file():
    print((folder / "results/summary.csv").read_text())
    files.download(str(report))
job.check_returncode()
'''
    note = f"""# ReDexter · Phase 1
Private fixture smoke test at {revision}. Use a fresh, private Colab CPU runtime without Drive,
secrets or personal data. Run the single code cell once. It installs tools inside Colab,
uses only the two embedded owned APKs and downloads reports.zip. Keep this notebook private.
The report distinguishes blocked Android checks from completed builds.
"""
    book = {"nbformat": 4, "nbformat_minor": 4,
            "metadata": {"kernelspec": {"name": "python3", "display_name": "Python 3"}},
            "cells": [{"cell_type": "markdown", "metadata": {}, "source": note.splitlines(True)},
                      {"cell_type": "code", "execution_count": None, "outputs": [],
                       "metadata": {"cellView": "form"}, "source": cell.splitlines(True)}]}
    dest.parent.mkdir(parents=True, exist_ok=True)
    with dest.open("x") as f:
        json.dump(book, f, indent=1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=ROOT / "runs/ReDexter-Phase1.ipynb")
    parser.add_argument("--trip", type=Path, default=ROOT / "runs/field-trip-52930328226/original.apk")
    parser.add_argument("--fare", type=Path, default=ROOT / "runs/fare-52939376866/original.apk")
    args = parser.parse_args()
    if not args.out.resolve().is_relative_to(ROOT / "runs"):
        parser.error("keep the private notebook under runs/")
    revision = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    if subprocess.check_output(["git", "status", "--porcelain", "--", "benchmarks/colab",
                                "redexter/rsmali", "scripts/prepare_phase1.py"], cwd=ROOT):
        raise SystemExit("commit the runner before labeling a notebook with its revision")
    make({"trip": args.trip, "fare": args.fare}, args.out, revision)
    print(args.out)
