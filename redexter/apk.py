"""Single APK round trip through a disposable private Colab CPU worker."""
import hashlib
import json
from pathlib import Path
import re
import secrets
import shlex
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory, mkdtemp
import time
import zipfile

from .rsmali.archives import unpack
from .rsmali.timing import Stages
from .rsmali.tree import inventory

START = """import os, subprocess, sys, zipfile
from pathlib import Path
root = Path('/content/redexter')
if Path('/content/drive/MyDrive').exists():
    raise RuntimeError('Drive must be unmounted')
root.mkdir()
with zipfile.ZipFile('/content/input.zip') as z:
    z.extractall(root)
with (root / 'worker.log').open('xb') as log:
    subprocess.Popen([sys.executable, '-u', '-m', 'redexter.apk_worker'], cwd=root,
                     stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
"""


def digest(path):
    checksum = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            checksum.update(chunk)
    return checksum.hexdigest()


def configure(parser):
    parser.add_argument("file", type=Path, help="authorized standalone APK")
    parser.add_argument("--out", type=Path, help="fresh output folder (default runs/apk/<unique>)")
    parser.add_argument("--colab", action="store_true", help="confirm upload to your private CPU Colab VM")
    parser.add_argument("--session", help="keep a named private CPU VM for incremental edits")
    parser.add_argument("--close-session", action="store_true", help="stop the named VM and exit")
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--mode", choices=("full", "decompile", "incremental"), default="full")
    modes.add_argument("--decompile", dest="mode", action="store_const", const="decompile",
                       help="generate a workspace without rebuilding")
    modes.add_argument("--incremental", dest="mode", action="store_const", const="incremental",
                       help="rebuild only edited DEX partitions")
    parser.add_argument("--dex", action="append", help="decompile only this DEX, e.g. classes9.dex (repeatable)")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--resume", type=Path, help="extract a saved result ZIP offline")
    parser.add_argument("--max-result-gib", type=int, default=8, help="expanded APK result limit in GiB (default 8)")
    group.add_argument("--replace", nargs=2, metavar=("OLD", "NEW"), help="replace one unique DEX string")
    group.add_argument("--project", type=Path, help="previous project directory containing edited view/*.rsm")
    group.add_argument("--plan", type=Path, help="JSON plan from the offline RSmali editor")
    parser.set_defaults(func=run)


def changed_views(project, original):
    """Use the generated view index only to select uploads. The worker checks every edit."""
    index = project / "view-index.json"
    if not index.exists():
        return None
    if index.is_symlink() or not index.is_file():
        raise ValueError("invalid view index")
    data = json.loads(index.read_bytes())
    if data["apk"] != original or data["manifest"] != digest(project / "project.json"):
        raise ValueError("view index does not match APK or project")
    views = project / "view"
    names = inventory(views)[1]
    if names != sorted(data["views"]):
        raise ValueError("edited view file list changed")
    changes = {}
    for name in names:
        item = data["views"][name]
        if digest(views / name) != item["sha256"]:
            changes[name] = item["source"]
    if not changes:
        raise ValueError("no views changed since decompilation")
    # Catch small unsupported edits before starting a paid session. The remote
    # worker still checks the entire change set against the actual input APK.
    if len(changes) <= 8:
        from .rsmali.edits import compile_view
        from .rsmali.parser import parse
        from .rsmali.project import _file
        for name, expected in changes.items():
            if not name.endswith(".rsm"):
                raise ValueError("invalid changed view filename")
            source = _file(project / "original", name[:-4] + ".smali")
            if source.stat().st_size > 2 * 1024**2:
                continue
            raw = source.read_bytes()
            if hashlib.sha256(raw).hexdigest() != expected:
                raise ValueError(f"stale original for {name}")
            try:
                compile_view(parse(raw), (views / name).read_bytes())
            except ValueError as exc:
                raise ValueError(f"{name}: {exc}") from exc
    return changes


def bundle(args, path, reuse=False):
    root = Path(__file__).parent
    lib = root.parent / "benchmarks/colab"
    options = dict(sha256=digest(args.file), replace=args.replace, mode=args.mode, dex=args.dex,
                   plan=bool(args.plan), project=bool(args.project))
    with zipfile.ZipFile(path, "x", zipfile.ZIP_DEFLATED, compresslevel=1) as z:
        for name in ("__init__.py", "apk_worker.py"):
            z.write(root / name, "redexter/" + name)
        for file in (root / "rsmali").glob("*.py"):
            z.write(file, "redexter/rsmali/" + file.name)
        z.writestr("benchmarks/__init__.py", "")
        for name in ("__init__.py", "inputs.py", "android.py"):
            z.write(lib / name, "benchmarks/colab/" + name)
        if not reuse:
            z.write(args.file, "input.apk", compress_type=zipfile.ZIP_STORED)

        if args.plan:
            z.write(args.plan, "plan.json")
        if args.project:
            meta = args.project / "project.json"
            if meta.is_symlink() or not meta.is_file():
                raise ValueError("missing ordinary project.json")
            changes = changed_views(args.project, options["sha256"]) if args.mode == "incremental" else None
            if changes is None:
                z.write(meta, "project.json")
            else:
                options["changes"] = changes
                print(f"Uploading {len(changes)} changed view(s)" + (" using cached APK" if reuse else " with the original APK"))
            views = args.project / "view"
            for name in changes if changes else inventory(views)[1]:
                if name.endswith(".rsm"):
                    z.write(views / name, "views/" + name)
        z.writestr("options.json", json.dumps(options))
    return options["sha256"]


def remote(tmp, session):
    def call(action, *args, timeout=600):
        result = subprocess.run(["colab", action, "-s", session, *args], capture_output=True,
                                text=True, timeout=timeout)
        if result.returncode:
            raise RuntimeError(f"Colab {action} failed. " + (result.stderr or result.stdout)[-500:])

    print(f"Starting private CPU session {session}", flush=True)
    clock = Stages(announce=True)
    printed = set()
    keep_session = False
    state = {}
    clock.start("Starting Colab")
    call("new")
    try:
        clock.start("Uploading bundle")
        call("upload", tmp / "input.zip", "/content/input.zip")
        clock.start("Launching worker")
        script = tmp / "start.py"
        script.write_text(START)
        try:
            call("exec", "-f", script, "--timeout", "120", timeout=150)
        except (RuntimeError, subprocess.TimeoutExpired) as launch_error:
            # A lost acknowledgement does not mean the worker failed to start.
            # Probe this new VM before shutting down. Never run the startup script twice.
            print("Checking for a running worker after launch error", flush=True)
            try:
                probe = tmp / "state.json"
                call("download", "/content/redexter/state.json", probe, timeout=60)
                if not isinstance(json.loads(probe.read_bytes()).get("stage"), str):
                    raise ValueError("missing worker stage")
            except (OSError, RuntimeError, ValueError, subprocess.TimeoutExpired):
                raise launch_error
        clock.start("Waiting for worker including polling")
        deadline = time.monotonic() + 3 * 3600
        last, failures = None, 0
        while time.monotonic() < deadline:
            target = tmp / "state.json"
            target.unlink(missing_ok=True)
            try:
                call("download", "/content/redexter/state.json", target, timeout=90)
            except (RuntimeError, subprocess.TimeoutExpired):
                failures += 1
                if failures >= 5:
                    raise
                time.sleep(5)
                continue
            failures = 0
            state = json.loads(target.read_bytes())
            for name, seconds in state.get("timings", {}).items():
                if name not in printed:
                    printed.add(name)
                    print(f"[worker {seconds:.2f}s] {name}", flush=True)
            stage = state["stage"]
            if stage != last:
                print(stage, flush=True)
                last = stage
            if stage == "failed":
                raise ValueError(state["error"])
            if stage == "finished":
                clock.start("Downloading and verifying ZIP")
                result = tmp / "result.zip"
                keep_session = True
                for attempt in range(3):
                    result.unlink(missing_ok=True)
                    try:
                        call("download", "/content/redexter/result.zip", result, timeout=1800)
                        if digest(result) != state["sha256"]:
                            raise RuntimeError("result transfer digest mismatch")
                        break
                    except (OSError, RuntimeError, subprocess.TimeoutExpired):
                        if attempt == 2:
                            raise
                        print("Retrying result download", flush=True)
                keep_session = False
                clock.start("Releasing Colab")
                return result
            time.sleep(12)
        raise RuntimeError("Colab worker exceeded three hours")
    finally:
        if keep_session:
            print(f"Result still on Colab while session lives. Recover with colab download -s {session} "
                  f"/content/redexter/result.zip result.zip then colab stop -s {session}", file=sys.stderr)
        else:
            try:
                call("stop", timeout=90)
            except (OSError, RuntimeError, subprocess.TimeoutExpired):
                print(f"Could not confirm cleanup. Check colab stop -s {session}", file=sys.stderr)
        clock.start()
        if state.get("stage") == "finished" and (tmp / "result.zip").exists() and not keep_session:
            (tmp / "timings.json").write_text(json.dumps(dict(local=clock.durations, worker=state.get("timings", {}))))


def extract_result(result, dest, original, limit):
    if result.is_symlink() or not result.is_file() or result.stat().st_size > limit * 1024**3 + 4194304:
        raise ValueError("expected an ordinary ZIP within the configured result limit")
    with zipfile.ZipFile(result) as z:
        entries = z.infolist()
        expanded = sum(e.file_size for e in entries)
        print(f"Result contains {len(entries):,} entries, {expanded / 1024**3:.2f} GiB expanded", flush=True)
        if len(entries) > 600000:
            raise ValueError("result exceeds 600,000 entries")
        if expanded > limit * 1024**3:
            raise ValueError(f"expanded result exceeds {limit} GiB. Increase --max-result-gib for offline recovery")
        required = expanded + len(entries) * 4096
        if required > shutil.disk_usage(dest.parent).free:
            raise ValueError(f"free at least {required / 1024**3:.2f} GiB for extraction")
        info = z.getinfo("report.json")
        if (info.file_size > 4 * 1024**2 or info.flag_bits & 1
                or info.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED)):
            raise ValueError("unsupported or oversized result report")
        report = json.loads(z.read(info))
        if not isinstance(report, dict):
            raise ValueError("invalid result report")
        if "error" not in report and report.get("input_sha256") != original:
            raise ValueError("saved result belongs to another APK")
    with TemporaryDirectory(dir=dest.parent) as folder:
        stage = Path(folder) / "output"
        unpack(result, stage, max_files=600000, max_size=limit * 1024**3)
        if json.loads((stage / "report.json").read_bytes()) != report:
            raise ValueError("result report changed during extraction")
        if report.get("mode") == "decompile" and "error" not in report:
            if not (stage / "project/project.json").is_file() or (stage / "rebuilt.apk").exists():
                raise ValueError("inconsistent decompile result")
        elif "error" not in report and digest(stage / "rebuilt.apk") != report.get("apk_sha256"):
            raise ValueError("output APK digest mismatch")
        if dest.exists() or dest.is_symlink():
            raise ValueError("output appeared during extraction")
        stage.rename(dest)


def run(args):
    started = time.perf_counter()
    clock = Stages(announce=True)
    timing = {"local": {}, "worker": {}}
    try:
        session = getattr(args, "session", None)
        if session:
            from .apk_session import execute
            if args.close_session:
                execute(args)
                return 0
            if args.resume or args.mode != "incremental":
                raise ValueError("--session requires --incremental without --resume")
        elif getattr(args, "close_session", False):
            raise ValueError("--close-session requires --session")
        clock.start("Validating input")
        if (args.file.suffix.lower() != ".apk" or not args.file.is_file()
                or not zipfile.is_zipfile(args.file)):
            raise ValueError("expected a standalone .apk file")
        with zipfile.ZipFile(args.file) as apk:
            for name in ("AndroidManifest.xml", "classes.dex"):
                if apk.namelist().count(name) != 1:
                    raise ValueError(f"expected exactly one {name}")
            if args.dex and (args.mode != "decompile" or len(set(args.dex)) != len(args.dex)
                             or any(n not in apk.namelist() or not re.fullmatch(r"classes(?:[2-9]|[1-9][0-9]+)?\.dex", n) for n in args.dex)):
                raise ValueError("--dex requires distinct existing DEX names and --decompile")
        editing = args.project or args.plan or args.replace
        if args.mode == "decompile" and editing:
            raise ValueError("--decompile does not accept edits")
        if args.mode == "incremental" and not editing and not args.resume:
            raise ValueError("--incremental requires --plan, --project or --replace")
        token = secrets.token_hex(6)
        dest = args.out or Path("runs/apk") / (args.file.stem + "-" + token)
        if dest.exists() or dest.is_symlink():
            raise ValueError(f"choose a fresh output folder, {dest} already exists")
        if not 1 <= args.max_result_gib <= 64:
            raise ValueError("--max-result-gib must be between 1 and 64")
        dest.parent.mkdir(parents=True, exist_ok=True)
        if args.resume:
            clock.start("Checking original APK")
            original = digest(args.file)
            result = args.resume
        else:
            if not shutil.which("colab"):
                raise ValueError("install and sign into google-colab-cli first")
            if not args.colab:
                if not sys.stdin.isatty() or input("Upload this APK and selected edits to a private CPU Colab VM? [y/N] ").lower() not in ("y", "yes"):
                    raise ValueError("no upload performed. Use --colab to confirm.")
            # Allocate the recovery location before paying for the remote job.
            saved = Path(mkdtemp(prefix=".redexter-result-", dir=dest.parent))
            try:
                if session:
                    clock.start()
                    original, result = execute(args, saved)
                else:
                    clock.start("Preparing bundle")
                    original = bundle(args, saved / "input.zip")
                    clock.start()
                    result = remote(saved, "redexter-" + token)
            finally:
                for name in ("input.zip", "state.json", "start.py"):
                    (saved / name).unlink(missing_ok=True)
                if not any(saved.iterdir()):
                    saved.rmdir()
        timing_file = result.parent / "timings.json"
        if not args.resume and timing_file.is_file():
            timing = json.loads(timing_file.read_bytes())
        try:
            clock.start("Extracting and verifying workspace")
            extract_result(result, dest, original, args.max_result_gib)
            clock.start()
        except BaseException:
            retry = ["redexter", str(args.file), "--resume", str(result), "--out", str(dest)]
            print("Saved result. Retry offline with " + shlex.join(retry), file=sys.stderr)
            raise
        report = json.loads((dest / "report.json").read_bytes())
        timing["generation_workers"] = report.get("generation_workers", 1)
        timing["generation"] = report.get("generation_seconds", {})
        if timing["generation_workers"] > 1:
            print(f"Generation details summed across {timing['generation_workers']} parallel workers")
        for name, seconds in timing["generation"].items():
            print(f"[generation {seconds:.2f}s] {name}")
        timing["local"].update(clock.durations)
        timing["elapsed_seconds"] = round(time.perf_counter() - started, 3)
        if timing["worker"]:
            slowest = max(timing["worker"], key=timing["worker"].get)
            print(f"Longest worker stage · {slowest} ({timing['worker'][slowest]:.2f}s)")
        print(f"Total elapsed · {timing['elapsed_seconds']:.2f}s")
        (dest / "timings.json").write_text(json.dumps(timing, indent=2))
        if not args.resume:
            timing_file.unlink(missing_ok=True)
            result.unlink()
            saved.rmdir()
        if "error" in report:
            raise ValueError(f"{report['error']} Partial project saved at {dest}")
        print(f"{report['package']} · {report['classes']} classes · token edits {report['token_edits']}")
        if "projection" in report:
            stats = report["projection"]
            print("Method views · " + " · ".join(f"{k} {v}" for k, v in stats.items()))
        if report.get("mode") == "decompile":
            print("Decompiled ·", ", ".join(report["decoded_dex"]))
            print("RSmali:", dest / "project/view")
            print("Report:", (dest / "index.html").resolve().as_uri())
            return 0
        if report.get("mode") == "incremental":
            print("Reassembled:", ", ".join(report["rebuilt_dex"]))
            print("Unchanged DEX verified:", len(report["reused_dex"]))
        print(f"Signature and payload verified. Strict comparison {report['strict']}. Android runtime untested.")
        print("RSmali:", dest / "project/view")
        print("APK:", dest / "rebuilt.apk")
        print("Report:", (dest / "index.html").resolve().as_uri())
        if report.get("differences"):
            print("Re-disassembly differences", json.dumps(report["differences"], sort_keys=True))
        return 0 if report["strict"] == "passed" else 1
    except (OSError, RuntimeError, ValueError, KeyError, subprocess.TimeoutExpired, zipfile.BadZipFile) as exc:
        print(f"APK error: {exc}", file=sys.stderr)
        return 2
