"""Prepare a private Colab discovery job or summarize its returned evidence."""
from base64 import b64encode
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys

from benchmarks.colab.inputs import manifest, partition, unique

ROOT = Path(__file__).resolve().parents[1]
REVISION = "04ecf1039e0f6a8348fb5e1aa3606c23e51b8a4f"
PROTOCOL = "benchmarks/phase3/protocol.json"
CASES = {"heading", "chess", "toy", "signboard"}


def job():
    files = ["benchmarks/__init__.py", "redexter/__init__.py", PROTOCOL,
             "benchmarks/phase2/run.py", "benchmarks/phase4/run.py"]
    for folder in ("benchmarks/colab", "redexter/rsmali"):
        names = subprocess.check_output(["git", "ls-tree", "-r", "--name-only", REVISION,
                                         folder], cwd=ROOT, text=True).splitlines()
        files.extend(n for n in names if n.endswith(".py"))
    data = subprocess.check_output(["git", "archive", "--format=zip", REVISION, "--", *files], cwd=ROOT)
    return f'''import base64, hashlib, io, sys, tempfile, zipfile
from pathlib import Path
import google.colab
payload = base64.b64decode({b64encode(data)!r})
if hashlib.sha256(payload).hexdigest() != "{sha256(data).hexdigest()}":
    raise ValueError("payload changed")
folder = Path(tempfile.mkdtemp(dir="/content", prefix="discovery-"))
print(folder, flush=True)
with zipfile.ZipFile(io.BytesIO(payload)) as archive:
    archive.extractall(folder)
sys.path.insert(0, str(folder))
from benchmarks.phase4.run import run
run(folder, "{REVISION}")
'''


def summarize(data):
    """Validate enrollment and match metadata without publishing raw source context."""
    from collections import Counter
    from redexter.rsmali.model import digest
    from redexter.rsmali.project import _json
    from redexter.rsmali.partial import _STRING
    from redexter.rsmali.references import clean_line

    if data["revision"] != REVISION or set(data["apps"]) != CASES:
        raise ValueError("wrong revision or incomplete enrollment")
    summary = dict(revision=REVISION, apps={})
    for app in manifest(ROOT / PROTOCOL)["apps"]:
        name = app["id"]
        if name not in CASES:
            continue
        raw = data["apps"][name]
        if "error" in raw:
            raise ValueError(f"inspect private failure for {name}")
        report = raw["report"]
        task = app["edits"]["request"]
        sites = report["candidates"]
        if (raw["sha256"] != app["sha256"] or report["literal"] != task["from"]
                or report["method"] != task["method"] or report["partition"] != partition(task["dex"])
                or report["truncated"] or report["total"] != len(sites)):
            raise ValueError(f"invalid query or incomplete results for {name}")
        by_method = Counter((s["partition"], s["method"]) for s in sites)
        seen = set()
        scopes = Counter()
        for site in sites:
            loc = {k: site[k] for k in ("file", "source_sha256", "partition", "owner",
                                         "method", "source_line", "view_line")}
            expected = digest(_json([report["snapshot"], task["from"], loc]))
            key = (site["partition"], site["method"])
            scope = ("exact_method" if site["method"] == task["method"] else "same_class"
                     if site["owner"] == task["method"].split("->")[0] else "other_class")
            lines = [c["text"] for c in site["context"] if c["line"] == site["source_line"]]
            match = _STRING.fullmatch(clean_line(lines[0].encode()).decode()) if len(lines) == 1 else None
            if (site["id"] != expected or expected in seen or site["scope"] != scope
                    or site["occurrences"] != by_method[key] or not match
                    or json.loads(match[2]) != task["from"]
                    or (not site["blocked"] and (not site["view_line"] or by_method[key] != 1))):
                raise ValueError(f"inconsistent location in {name}")
            seen.add(expected)
            scopes[scope] += 1
        exact = [s for s in sites if s["scope"] == "exact_method"]
        summary["apps"][name] = dict(classes=report["classes"], matches=len(sites),
            scopes=dict(scopes), eligible=sum(not s["blocked"] for s in sites),
            requested_method_present=report["partition"] in report["requested_method_partitions"],
            eligible_in_requested_method=sum(not s["blocked"] for s in exact))
    return summary


if __name__ == "__main__":
    if len(sys.argv) == 1:
        dest = ROOT / "runs/phase4/job.py"
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(job())
        print(dest)
    else:
        data = json.loads(Path(sys.argv[1]).read_bytes(), object_pairs_hook=unique)
        print(json.dumps(summarize(data), indent=2))
