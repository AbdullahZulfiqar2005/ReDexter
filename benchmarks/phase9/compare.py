"""Private CPU Colab replication of Phase 8 direct assembly, independent of the editor."""
from collections import Counter
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory

from benchmarks.colab.android import Android, bootstrap
from benchmarks.colab.inputs import digest, partition
from benchmarks.phase2.run import acquire
from benchmarks.phase8.trial import score, validate

PIN = "3a6f74d33ac5433677d874355db09c7c9ee5b8191ee61c3d4a1020da3055ee59"


def differences(first, second):
    """Count exact line replacements. Never treat recognized differences as passes."""
    before, after = [{p.relative_to(root) for p in root.rglob("*.smali")}
                     for root in (first, second)]
    changes = Counter(missing=len(before - after), extra=len(after - before))
    for path in before & after:
        a, b = (root.joinpath(path).read_bytes() for root in (first, second))
        if a == b:
            continue
        changes["files"] += 1
        x, y = a.splitlines(True), b.splitlines(True)
        if len(x) != len(y):
            changes["unequal_line_count_files"] += 1
            continue
        for old, new in zip(x, y):
            if old == new:
                continue
            match = re.fullmatch(rb'(\.field [^\r\n]+) = (false|null|0x0)(\r?\n)?', old)
            if match and new == match[1] + (match[3] or b""):
                changes["removed_" + match[2].decode()] += 1
            else:
                changes["other_lines"] += 1
    return dict(changes)


def compare(app, old, tools, root):
    apk = Path(app["apk"])
    if not apk.exists():
        acquire(app, Path.cwd())
    meta = tools.inspect(apk, app)
    original = root / "original"
    tools.decode(apk, meta, original)
    edit = app["edits"]["request"]
    if old["request"]["status"] == "blocked":
        owner = edit["method"].split("->")[0][1:-1]
        target = original / partition(edit["dex"]) / (owner + ".smali")
        if target.is_file() and target.resolve().is_relative_to(original):
            Path(app["id"] + ".smali").write_bytes(target.read_bytes())
    direct, replay = root / "direct", root / "replay"
    direct.mkdir()
    replay.mkdir()
    paths = tools.assemble(original, meta, direct)
    hashes = {k: digest(v) for k, v in paths.items()}
    for name, path in paths.items():
        tools.smali("disassemble", path, replay / partition(name))
    return dict(dex=hashes, reproduced=hashes == old["smali"]["dex"] == old["noop"]["dex"],
                differences=differences(original, replay))


def main():
    import google.colab
    if Path.cwd() != Path("/content/p9") or Path("/content/drive/MyDrive").exists():
        raise RuntimeError("private Colab only")
    path = Path("manifest.json")
    previous = json.loads(Path("report.json").read_bytes())
    score(path, previous, PIN)
    apps = validate(path)
    bootstrap()
    with TemporaryDirectory() as tmp:
        report = dict(toolchain=Android(Path(tmp)).prepare(), apps={})
    def arms(app):
        return previous["apps"][app["id"]]["variants"]
    for app in sorted(apps, key=lambda a: (arms(a)["request"]["status"] != "blocked", a["size"])):
        name = app["id"]
        print("starting", name[:5], flush=True)
        try:
            with TemporaryDirectory() as tmp:
                root = Path(tmp)
                result = compare(app, arms(app), Android(root), root)
        except Exception as exc:
            result = dict(error=str(exc)[:200])
        report["apps"][name] = result
        Path("temp.json").write_text(json.dumps(report, indent=2))
        Path("temp.json").replace("comparison.json")
        print(name[:5], result.get("reproduced"), result.get("differences", result.get("error")), flush=True)


if __name__ == "__main__":
    main()
