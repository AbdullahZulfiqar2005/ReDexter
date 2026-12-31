"""Remote follow-up. Only inspect the pinned original APKs, never rebuild or run."""
import json
from pathlib import Path

from benchmarks.colab.android import Android, bootstrap
from benchmarks.colab.inputs import manifest, partition
from benchmarks.phase2.run import acquire
from redexter.rsmali.discovery import discover


def run(folder, revision):
    import google.colab  # noqa: F401
    if not folder.is_relative_to(Path("/content")) or Path("/content/drive/MyDrive").exists():
        raise RuntimeError("Use private Colab storage without Drive")
    apps = manifest(folder / "benchmarks/phase3/protocol.json")["apps"]
    results = {"revision": revision, "apps": {}}
    bootstrap()
    for app in apps:
        name = app["id"]
        if name not in ("heading", "chess", "toy", "signboard"):
            continue
        work = folder / name
        work.mkdir()
        try:
            if not acquire(app, work):
                raise ValueError("download failed")
            android = Android(work)
            apk = work / app["apk"]
            meta = android.inspect(apk, app)
            android.decode(apk, meta, work / "decoded")
            request = app["edits"]["request"]
            report = discover(work / "decoded", request["from"], request["method"],
                              partition(request["dex"]), limit=1000)
            results["apps"][name] = dict(sha256=app["sha256"], report=report)
            print(name, report["total"], flush=True)
        except Exception as exc:
            results["apps"][name] = dict(error=str(exc)[:250])
        (folder / "private.json").write_text(json.dumps(results, indent=2))
