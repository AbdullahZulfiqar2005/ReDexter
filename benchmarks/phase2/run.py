"""Private Colab launcher. No Drive mount, no cached app substitutions."""
import base64
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from urllib.request import urlopen
import zipfile

MIRRORS = ("https://f-droid.org/repo/", "https://ftp.fau.de/fdroid/repo/",
           "https://mirror.cyberbits.eu/fdroid/repo/", "https://f-droid.org/archive/")


def acquire(app, folder):
    for mirror in MIRRORS:
        try:
            with urlopen(mirror + app["apk"], timeout=30) as stream:
                data = stream.read(app["size"] + 1)
            if len(data) != app["size"] or hashlib.sha256(data).hexdigest() != app["sha256"]:
                raise ValueError("size or hash mismatch")
            (folder / app["apk"]).write_bytes(data)
            return mirror
        except (OSError, ValueError) as exc:
            print(app["id"], mirror, str(exc)[:120], flush=True)
    return None  # The runner records missing inputs without dropping enrolled apps.


def preserve(folder, apps, sources):
    results = folder / "results"
    report = json.loads((results / "report.json").read_bytes())
    with zipfile.ZipFile(folder / "private.zip", "x") as out:
        out.write(results / "reports.zip", "reports.zip")
        out.writestr("sources.json", json.dumps(sources))
        for app in apps:
            name = app["id"]
            for arm, row in report["apps"][name]["variants"].items():
                path = results / name / arm / "test.apk"
                expected = row.get("apk_sha256")
                if arm == "original":
                    path, expected = folder / app["apk"], app["sha256"]
                if expected and path.is_file():
                    if hashlib.sha256(path.read_bytes()).hexdigest() != expected:
                        raise ValueError(f"artifact mismatch {name}/{arm}")
                    out.write(path, f"{name}/{arm}.apk")


def run(revision, payload, sha, protocol="benchmarks/phase2/protocol.json"):
    import google.colab  # noqa: F401
    if not Path("/content").is_dir() or Path("/content/drive/MyDrive").exists():
        raise RuntimeError("use a fresh Colab VM without Drive")
    folder = Path(tempfile.mkdtemp(dir="/content", prefix="pilot-"))
    print(folder, flush=True)
    data = base64.b64decode(payload)
    if hashlib.sha256(data).hexdigest() != sha:
        raise ValueError("job payload changed")
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        archive.extractall(folder)
    manifest = folder / "manifest.json"
    (folder / protocol).rename(manifest)
    apps = json.loads(manifest.read_bytes())["apps"]
    sources = {a["id"]: acquire(a, folder) for a in apps}
    print(sources, flush=True)
    result = subprocess.run([sys.executable, "-u", "-m", "benchmarks.colab", manifest,
                             "--out", "results", "--setup"], cwd=folder,
                            env=dict(os.environ, REDEXTER_REVISION=revision))
    preserve(folder, apps, sources)
    print("Private bundle", folder / "private.zip", flush=True)
    result.check_returncode()
