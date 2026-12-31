"""Run only in a private Colab VM, with no Google Drive mount."""
import argparse
import importlib.util
import os
from pathlib import Path
import platform
from tempfile import TemporaryDirectory

from .android import Android, bootstrap
from .device import disposable
from .inputs import digest, manifest
from .runner import enroll, run_app, save


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("manifest", type=Path)
    cli.add_argument("--out", type=Path, required=True)
    cli.add_argument("--setup", action="store_true")
    cli.add_argument("--no-device", action="store_true")
    cli.add_argument("--retain", action="store_true", help="keep decoded and intermediate files")
    args = cli.parse_args()
    if (not Path("/content").is_dir() or not importlib.util.find_spec("google")
            or not importlib.util.find_spec("google.colab")):
        cli.error("heavy work is limited to a private Google Colab runtime")
    if args.out.exists() or args.out.is_symlink():
        cli.error("use a fresh output directory")
    if not args.out.resolve().is_relative_to("/content") or Path("/content/drive/MyDrive").is_dir():
        cli.error("use local /content storage in a fresh runtime without Drive")
    out = args.out
    out.mkdir(parents=True)
    report = dict(schema=1, manifest_sha256=digest(args.manifest), python=platform.python_version(),
                  revision=os.environ.get("REDEXTER_REVISION", "unrecorded"), apps={}, status="running")
    try:
        spec = manifest(args.manifest)
        report["apps"] = enroll(spec)
        save(out, report)
        if args.setup:
            bootstrap()
        with TemporaryDirectory(dir="/content") as tmp:
            tools = Android(Path(tmp))
            report["tools"] = tools.prepare()
            with disposable(tools, not args.no_device) as (device, reason):
                report["device"] = reason or "disposable Android API 30 x86_64"
                for app in spec["apps"]:
                    try:
                        run_app(tools, device, reason, app, args.manifest.parent, out, report, args.retain)
                    except Exception as exc:
                        report["apps"][app["id"]]["error"] = str(exc)[:500]
                    save(out, report)
        report["status"] = "finished"
    except Exception as exc:
        report.update(status="error", error=str(exc)[:500])
        raise
    finally:
        save(out, report)
        print("Private report:", out / "reports.zip")
    failed = [row for app in report["apps"].values() for row in app["variants"].values()
              if row["status"] in {"failed", "not_run", "running"}]
    return 1 if failed or any("error" in app for app in report["apps"].values()) else 0


if __name__ == "__main__":
    raise SystemExit(main())
