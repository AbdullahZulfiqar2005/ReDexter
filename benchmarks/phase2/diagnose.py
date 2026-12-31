"""Post-run diagnostics for the private Colab VM. Read existing APKs only."""
from collections import Counter
import difflib
import json
from pathlib import Path
import re
import subprocess
import tempfile


def compare(first, second):
    a, b = ({p.relative_to(root): p for p in root.rglob("*.smali")} for root in (first, second))
    changes = Counter()
    for key in a.keys() & b.keys():
        x, y = a[key].read_bytes(), b[key].read_bytes()
        if x != y:
            changes["files"] += 1
            def fields(data):
                return Counter(line.strip() for line in data.splitlines()
                               if line.strip().startswith(b".field "))
            if fields(x) != fields(y):
                changes["changed_field_multisets"] += 1
                removed, added = fields(x) - fields(y), fields(y) - fields(x)
                for line in removed:
                    if line + b" = null" in added:
                        changes["implicit_to_null"] += 1
                    if line + b" = 0x0" in added:
                        changes["implicit_to_zero"] += 1
                    field, _, value = line.partition(b" = ")
                    if field in added:
                        kind = value.decode() if value in (b"null", b"0x0", b"false") else "other"
                        changes["removed_" + kind] += 1
                        changes["explicit_to_implicit"] += 1
            for line in difflib.unified_diff(x.decode().splitlines(), y.decode().splitlines(), n=0):
                if line.startswith(("+", "-")) and not line.startswith(("+++", "---")):
                    changes[line[0] + (line[1:].strip().split() or ["blank"])[0]] += 1
    return dict(unmatched=len(a.keys() ^ b.keys()), **dict(changes.most_common(20)))


def diagnose(folder):
    import google.colab  # noqa: F401
    from benchmarks.colab.android import Android
    from benchmarks.colab.inputs import digest, manifest
    report = json.loads((folder / "results/report.json").read_bytes())
    result = {"packages": subprocess.check_output(
        ["dpkg-query", "-W", "aapt", "libsmali-java", "zipalign", "apksigner"], text=True),
        "java": subprocess.check_output(["java", "-version"], text=True,
                                       stderr=subprocess.STDOUT).splitlines()[-3:]}
    for app in manifest(folder / "manifest.json")["apps"]:
        name = app["id"]
        info = report["apps"][name]
        arms = info["variants"]
        if "input" not in info:
            continue
        with tempfile.TemporaryDirectory(dir=folder) as tmp:
            root = Path(tmp)
            tools = Android(root)
            original = root / "decoded"
            apk = folder / app["apk"]
            if digest(apk) != app["sha256"]:
                raise ValueError(name)
            tools.decode(apk, info["input"], original)
            request = app["edits"]["request"]
            owner, method = request["method"].split("->")
            target = original / "smali" / (owner[1:-1] + ".smali")
            data = target.read_text() if target.exists() else ""
            bodies = re.findall(r"^\.method (.*?)\n(.*?)^\.end method", data, re.M | re.S)
            literal = json.dumps(request["from"])
            sites = {sig.split()[-1]: len(re.findall(
                r'(?m)^\s*const-string(?:/jumbo)? [vp]\d+, ' + re.escape(literal) + r'$', body))
                for sig, body in bodies}
            result[name] = {"owner": target.exists(), "target": sites.get(method),
                            "literal_methods": [k for k, v in sites.items() if v]}
            for arm in ("smali", "noop"):
                row = arms[arm]
                if row.get("redecode") != "failed":
                    continue
                path = folder / "results" / name / arm / "test.apk"
                if digest(path) != row["apk_sha256"]:
                    raise ValueError(arm)
                other = root / arm
                other.mkdir()
                tools.decode(path, info["input"], other / "decoded")
                result[name][arm] = compare(original, other / "decoded")
    (folder / "diagnosis.json").write_text(json.dumps(result, indent=2))
