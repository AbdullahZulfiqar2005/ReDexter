"""Android work for the APK CLI. Executed only on a fresh private Colab VM."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from difflib import unified_diff
from html import escape
import json
import os
from pathlib import Path
import re
import shutil
import traceback
import zipfile

from benchmarks.colab.android import Android, bootstrap
from benchmarks.colab.inputs import digest, partition
from .rsmali.discovery import unique_plan
from .rsmali.experiment import _apply, _load
from .rsmali.timing import Stages
from .rsmali.tree import Tree, inventory


def edit(tree, options, job):
    if options.get("project"):
        supplied = job / "views"
        if options.get("changes"):
            for name, entry in tree.classes.items():
                if options["changes"].get(entry["view"]) != entry["sha256"]:
                    raise ValueError("stale changed view or mismatched original")
        elif digest(job / "project.json") != digest(tree.root / "project.json"):
            raise ValueError("project does not match the APK disassembly")
        if inventory(supplied)[1] != inventory(tree.root / "view")[1]:
            raise ValueError("edited view file list changed")
        for entry in tree.classes.values():
            name = entry["view"]
            shutil.copyfile(supplied / name, tree.root / "view" / name)
        return
    plan = job / "plan.json"
    if options.get("replace"):
        old, new = options["replace"]
        data = unique_plan(tree, old, new)
        plan.write_text(json.dumps(data))
    if plan.exists():
        _, groups = _load(plan)
        for name, edits in groups.items():
            _apply(tree.select(name), edits)


def export(tree, output, requested, stage=lambda name: None, changed=None):
    dest = output / "export"
    stage("Compiling views and writing Smali")
    count = tree.write(dest)
    if bool(count) != requested:
        raise ValueError("expected changed tokens" if requested else "unexpected edit")
    stage("Verifying exported files")
    if requested:
        tree.verify(dest)
    else:
        # A no-edit export must match the original bytes independently of the renderer.
        if inventory(dest) != (tree.info["folders"], list(tree.files)):
            raise ValueError("export directory inventory differs")
        for name in tree.files:
            if (dest / name).read_bytes() != tree.original(name):
                raise ValueError(f"unexpected export change {name}")
    stage("Generating edit diff")
    with (output / "changes.diff").open("w", encoding="utf8") as diff:
        for name in sorted(tree.classes) if requested else ():
            before, after = tree.original(name), (dest / name).read_bytes()
            if before != after:
                if changed is not None:
                    changed.append(name)
                diff.writelines(unified_diff(before.decode().splitlines(True), after.decode().splitlines(True),
                                            "original/" + name, "export/" + name))
    return count


def report_page(out, report):
    package = escape(report.get("package", "APK"))
    links = "".join(f'<a href="{name}">{label}</a> ' for name, label in [
        ("project/original/", "Original Smali"), ("project/view/", "RSmali files"),
        ("export/", "Exported Smali"), ("changes.diff", "Changes"),
        ("rebuilt.apk", "Signed APK"), ("report.json", "JSON report")] if (out / name).exists())
    delta = out / "changes.diff"
    patch = "No token changes."
    if delta.is_file():
        with delta.open() as file:
            patch = file.read(24000) or patch
    note = ("Signed with a disposable test key. Android runtime untested."
            if "error" not in report else "Incomplete run. See the error below.")
    if "error" not in report and report.get("mode") == "decompile":
        note = "Decompilation only. No APK was built."
    if "error" not in report and report.get("mode") == "incremental":
        note += " Strict comparison covers rebuilt partitions. Other DEX hashes were checked against the input."
    return f"""<!doctype html><meta charset="utf-8"><title>ReDexter APK report</title>
<style>body{{background:#101b26;color:#f5f8fa;max-width:960px;margin:5% auto;padding:20px;font:16px/1.6 system-ui}}
a{{color:#6ee7c6;margin-right:16px}}pre{{padding:20px;background:#1b3041;white-space:pre-wrap;overflow-wrap:anywhere}}</style>
<small>REDEXTER / APK</small><h1>{package}</h1>{links}
<p>{note}</p>
<h2>Changes</h2><pre>{escape(patch)}</pre>
<h2>Checks</h2><pre>{escape(json.dumps(report, indent=2))}</pre>"""


def explain_difference(before, after):
    """Classify exact omissions without relaxing the strict comparison."""
    changes = Counter()
    old, new = before.splitlines(True), after.splitlines(True)
    if len(old) != len(new):
        return Counter(line_count_changed=1)
    for a, b in zip(old, new):
        if a == b:
            continue
        match = re.fullmatch(rb"(\.field [^\r\n]+) = (false|null|0x0)(\r?\n)?", a)
        if match and b == match[1] + (match[3] or b""):
            changes["omitted_" + match[2].decode()] += 1
        else:
            changes["other_lines"] += 1
    return changes


def selected_inputs(job, options, dex):
    """Determine scope from paths, then validate each against the fresh disassembly."""
    targets = set()
    if options.get("plan"):
        _, groups = _load(job / "plan.json")
        targets = set(groups)
    elif options.get("changes"):
        targets = {name[:-4] + ".smali" for name in options["changes"] if name.endswith(".rsm")}
        if len(targets) != len(options["changes"]):
            raise ValueError("invalid changed view name")
    if not targets:
        return list(dex), targets
    lookup = {partition(name): name for name in dex}
    parts = set()
    for name in targets:
        top, sep, _ = name.partition("/")
        if not sep or top not in lookup or not name.endswith(".smali") or any(
                p in ("", ".", "..") for p in name.split("/")):
            raise ValueError("unknown or invalid edit partition")
        parts.add(lookup[top])
    return [n for n in dex if n in parts], targets


def subset(src, targets, dest):
    if not targets:
        return src
    if not targets.issubset(set(inventory(src)[1])):
        raise ValueError("target class missing from original APK")
    for name in sorted(targets):
        (dest / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src / name, dest / name)
    return dest


def preserve_dex(apk, meta, paths, work):
    """Supply original bytes to the packager for every untouched partition."""
    reused = []
    with zipfile.ZipFile(apk) as z:
        for name, expected in meta["dex"].items():
            if name in paths:
                continue
            target = work / name
            with z.open(name) as stream, target.open("xb") as f:
                shutil.copyfileobj(stream, f)
            if digest(target) != expected:
                raise ValueError("original DEX digest mismatch")
            paths[name] = target
            reused.append(name)
    return reused


def cached_decode(tools, apk, selected, src, cache):
    """Cache pristine partitions only. Verify the copy before handing it to the editor."""
    def hashes(folder):
        return {n: digest(folder / n) for n in inventory(folder)[1]}

    missing = [n for n in selected if not (cache / selected[n]).exists()]
    if missing:
        tools.decode(apk, {"dex": {n: selected[n] for n in missing}}, src)
    else:
        src.mkdir()
    for name, sha in selected.items():
        entry = cache / sha
        folder = src / partition(name)
        if name in missing:
            pending = src.parent / ("cache-" + sha)
            shutil.copytree(folder, pending / "src")
            (pending / "hashes.json").write_text(json.dumps(hashes(folder)))
            if not entry.exists():
                pending.rename(entry)
        else:
            shutil.copytree(entry / "src", folder, symlinks=True)
            if hashes(folder) != json.loads((entry / "hashes.json").read_bytes()):
                raise ValueError("cached disassembly changed")
    return len(selected) - len(missing)


def build(job, out, options, stage):
    mode = options.get("mode", "full")
    requested = bool(options.get("replace") or options.get("project") or options.get("plan"))
    if mode not in ("full", "decompile", "incremental") or (mode == "decompile" and requested) or (
            mode == "incremental" and not requested):
        raise ValueError("inconsistent execution mode")
    stage("Checking input digest")
    apk = job / "input.apk"
    if digest(apk) != options["sha256"]:
        raise ValueError("input APK digest mismatch")
    persistent = job.parent == Path("/content/redexter")
    ready = job.parent / "tools-ready"
    if persistent and ready.is_file():
        stage("Preparing cached Android tools")
    else:
        stage("Installing Android tools")
        bootstrap()
        if persistent:
            ready.touch()
    tools = Android(job)

    def inspect_input():
        info = tools.run("aapt", "dump", "badging", apk)
        match = re.search(r"^package: name='([^']+)'", info, re.M)
        if not match:
            raise ValueError("no Android package name")
        return match[1], tools.inspect(apk, dict(sha256=options["sha256"], package=match[1]))

    if persistent:
        # The fresh test key is used only for signing, never for input verification.
        stage("Preparing test key and verifying standalone APK in parallel")
        with ThreadPoolExecutor(max_workers=1) as pool:
            prepared = pool.submit(tools.prepare)
            package, meta = inspect_input()
            versions = prepared.result()
    else:
        versions = tools.prepare() if mode != "decompile" else {}
        stage("Verifying standalone APK")
        package, meta = inspect_input()
    stage("Disassembling DEX partitions")
    src = job / "decoded"
    dex = meta["dex"]
    selected, targets = list(dex), set()
    if mode == "incremental":
        selected, targets = selected_inputs(job, options, dex)
    elif mode == "decompile" and options.get("dex"):
        selected = options["dex"]
    scope_dex = {n: dex[n] for n in selected}
    hits = 0
    if persistent:
        hits = cached_decode(tools, apk, scope_dex, src, job.parent)
    else:
        tools.decode(apk, {"dex": scope_dex}, src)
    inputs = subset(src, targets, job / "selected")
    stage("Generating RSmali and byte maps")
    stats = Counter()
    profile = {}
    workers = min(2, os.cpu_count() or 1) if sum(p.stat().st_size for p in src.parent.glob("classes*.dex")) >= 2**20 else 1
    tree = Tree.generate(inputs, out / "project", stats=stats, profile=profile, workers=workers, stage=stage)
    report = dict(mode=mode, package=package, input_sha256=options["sha256"], classes=len(tree.classes),
                  methods=sum(v["methods"] for v in tree.classes.values()),
                  readable_methods=sum(v["readable"] for v in tree.classes.values()),
                  generation_workers=workers, generation_seconds=profile, projection=dict(stats),
                  decoded_dex=selected, cached_partitions=hits, token_edits=0, runtime="not_run", tools=versions)
    tree.save_view_index(options["sha256"])
    if mode == "decompile":
        stage("Writing report")
        report.update(strict="not_run", input_signature_verified=True, rebuilt_dex=[])
        (out / "report.json").write_text(json.dumps(report, indent=2))
        (out / "index.html").write_text(report_page(out, report))
        return
    stage("Applying requested edits")
    edit(tree, options, job)
    changed = []
    count = export(tree, out, requested, stage, changed)
    build_src = out / "export"
    rebuild = list(dex)
    if mode == "incremental":
        touched = {name.split("/", 1)[0] for name in changed}
        rebuild = [name for name in dex if partition(name) in touched]
        if not rebuild or len(rebuild) != len(touched):
            raise ValueError("invalid incremental partition scope")
        for name in changed:
            shutil.copyfile(build_src / name, src / name)
        build_src = src
    stage("Assembling DEX")
    work = job / "assembly"
    work.mkdir()
    scope = {"dex": {n: dex[n] for n in rebuild}}
    paths = tools.assemble(build_src, scope, work)
    if set(paths) != set(rebuild):
        raise ValueError("incomplete assembly")
    reused = preserve_dex(apk, meta, paths, work) if mode == "incremental" else []
    stage("Packaging and aligning APK")
    compression = {"compresslevel": 1} if persistent else {}
    final, hashes = tools.package(apk, meta, paths, work, stage, **compression)
    final.rename(out / "rebuilt.apk")
    stage("Disassembling rebuilt DEX")
    check = job / "recheck"
    check.mkdir()
    tools.decode(out / "rebuilt.apk", scope, check / "source")
    stage("Comparing rebuilt Smali")
    mismatches = []
    differences = Counter()
    a, b = build_src, check / "source"
    left, right = set(inventory(a)[1]), set(inventory(b)[1])
    if mode == "incremental":
        left = {name for name in left if name.split("/", 1)[0] in touched}
    for name in sorted(left | right):
        if name not in left or name not in right or digest(a / name) != digest(b / name):
            mismatches.append(name)
            if name not in left or name not in right:
                differences["extra_files" if name not in left else "missing_files"] += 1
            else:
                differences.update(explain_difference((a / name).read_bytes(), (b / name).read_bytes()))
    stage("Writing report")
    if any(hashes["dex"][n] != dex[n] for n in reused):
        raise ValueError("reused DEX changed during packaging")
    report.update(token_edits=count, export_verified=True, signature_verified=True, payload_verified=True,
                  rebuilt_dex=rebuild, reused_dex=reused, strict_scope=rebuild,
                  strict="failed" if mismatches else "passed", different_files=len(mismatches),
                  differences=dict(differences), **hashes)
    (out / "mismatches.txt").write_text("\n".join(mismatches))
    (out / "report.json").write_text(json.dumps(report, indent=2))
    (out / "index.html").write_text(report_page(out, report))


def main():
    import google.colab
    job = Path.cwd()
    root = Path("/content/redexter")
    if (job != root and not (job.parent == root and job.name.startswith("job-"))) or Path("/content/drive/MyDrive").exists():
        raise RuntimeError("fresh private Colab runtime required")
    clock = Stages()
    def status(stage, **kwargs):
        stage = {"sign": "Signing and checking signature", "payload": "Verifying APK payload"}.get(stage, stage)
        clock.start(None if stage in {"failed", "finished"} else stage)
        tmp = job / "state.tmp"
        tmp.write_text(json.dumps(dict(stage=stage, timings=clock.durations, **kwargs)))
        tmp.replace(job / "state.json")
    try:
        out = job / "output"
        out.mkdir()
        build(job, out, json.loads((job / "options.json").read_bytes()), status)
    except Exception as exc:
        traceback.print_exc()
        if not (out / "project/project.json").exists():
            status("failed", error=str(exc)[:800])
            return
        report = dict(error=str(exc)[:800], runtime="not_run")
        (out / "report.json").write_text(json.dumps(report, indent=2))
        (out / "index.html").write_text(report_page(out, report))
    try:
        status("Packaging results")
        with zipfile.ZipFile("result.zip", "x", zipfile.ZIP_DEFLATED, compresslevel=1) as z:
            for path in out.rglob("*"):
                # Signed APKs are already compressed and must be delivered intact.
                stored = path == out / "rebuilt.apk" and job.parent == root
                z.write(path, path.relative_to(out), compress_type=zipfile.ZIP_STORED if stored else None)
        status("Hashing result archive")
        status("finished", sha256=digest(Path("result.zip")))
    except Exception as exc:
        traceback.print_exc()
        status("failed", error=str(exc)[:800])


if __name__ == "__main__":
    main()
