"""Colab follow-up. Compare built edits to direct builds without using RSmali maps."""
import json
from pathlib import Path
import re
import tempfile

from benchmarks.colab.android import Android
from benchmarks.colab.inputs import digest, manifest


def archive_tree(root):
    return {str(p.relative_to(root)): digest(p) for p in root.rglob("*.smali")}


def one_literal(before, after, request):
    """Require one replacement inside the named method in direct disassembly."""
    identity = request["method"].split("->")[1].encode()
    old = json.dumps(request["from"], ensure_ascii=False).encode()
    new = json.dumps(request["to"], ensure_ascii=False).encode()
    inside = False
    matches = 0
    expected = []
    for line in before.splitlines(keepends=True):
        if line.startswith(b".method "):
            inside = line.split()[-1] == identity
        if line.startswith(b".end method"):
            inside = False
        if inside and re.fullmatch(rb'const-string(?:/jumbo)? [vp]\d+, ' + re.escape(old), line.strip()):
            matches += 1
            line = line.replace(old, new, 1)
        expected.append(line)
    return matches == 1 and before != after and b"".join(expected) == after


def compare(folder):
    import google.colab  # noqa: F401
    report = json.loads((folder / "results/report.json").read_bytes())
    if report["status"] != "finished":
        raise ValueError("unfinished run")
    checks = {}
    for app in manifest(folder / "manifest.json")["apps"]:
        name = app["id"]
        info = report["apps"][name]
        for key, request in app["edits"].items():
            if "apk_sha256" not in info["variants"][key]:
                continue
            with tempfile.TemporaryDirectory(dir=folder) as tmp:
                tools = Android(Path(tmp))
                direct, edited = [Path(tmp) / arm / "src" for arm in ("smali", key)]
                for arm, root in (("smali", direct), (key, edited)):
                    root.parent.mkdir()
                    path = folder / "results" / name / arm / "test.apk"
                    if digest(path) != info["variants"][arm]["apk_sha256"]:
                        raise ValueError("unexpected artifact")
                    tools.decode(path, info["input"], root)
                a, b = archive_tree(direct), archive_tree(edited)
                target = "smali/" + request["method"].split(";->")[0][1:] + ".smali"
                different = {p for p in a.keys() | b.keys() if a.get(p) != b.get(p)}
                checks[name + "/" + key] = dict(files=len(a), changed=len(different),
                    exact=different == {target} and target in a and target in b and one_literal(
                        (direct / target).read_bytes(), (edited / target).read_bytes(), request))
    (folder / "comparison.json").write_text(json.dumps(checks, indent=2))
