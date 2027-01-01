"""Private, text-only projection comparison. No assembly or device tasks."""
from collections import Counter
import json
from pathlib import Path
import zipfile

from redexter.rsmali.edits import compile_view
from redexter.rsmali.model import digest
from redexter.rsmali.parser import parse
from redexter.rsmali.project import _json
from redexter.rsmali.projection import metrics
from redexter.rsmali.view import Field, mapping, rows


def main():
    import google.colab
    if Path.cwd() != Path("/content/phase10") or Path("/content/drive/MyDrive").exists():
        raise RuntimeError("private worker required")
    totals, app = Counter(), Counter()
    with zipfile.ZipFile("/content/source.zip") as z:
        baseline = json.loads(z.read("baseline.json"))["files"]
        for start in range(0, len(baseline), 2000):
            with zipfile.ZipFile(f"part-{start}.zip", "x", zipfile.ZIP_DEFLATED, compresslevel=1) as archive:
                for name in list(baseline)[start:start+2000]:
                    entry = baseline[name]
                    raw = z.read("source/" + name)
                    if entry["sha256"] != digest(raw):
                        raise ValueError("input mismatch")
                    doc = parse(raw)
                    displayed = list(rows(doc))
                    stats = metrics(doc, displayed)
                    if sum(stats.values()) != entry["methods"] or stats["verified"] != entry["readable"]:
                        raise ValueError("baseline changed")
                    view = "".join(r.text + "\n" for r in displayed).encode()
                    if compile_view(doc, view) != (raw, []):
                        raise ValueError("untouched export differs")
                    stats["classes"] = 1
                    stats["editable_methods"] = len({r.method for r in displayed
                        if any(isinstance(p, Field) for p in r.parts)})
                    stats["raw_rows"] = sum(r.kind == "raw" for r in displayed)
                    totals.update(stats)
                    if "/org/fdroid/" in name:
                        app.update(stats)
                    archive.writestr("view/" + entry["view"], view)
                    archive.writestr("maps/" + name + ".json", _json(mapping(doc, displayed)))
                    if totals["classes"] % 500 == 0:
                        print(totals["classes"], flush=True)
            print("saved", start, flush=True)
    result = {"all": dict(totals), "org_fdroid": dict(app),
              "parts": {p.name: digest(p.read_bytes()) for p in Path.cwd().glob("part-*.zip")}}
    Path("summary.json").write_text(json.dumps(result, indent=2))
    print("complete", dict(totals), flush=True)


if __name__ == "__main__":
    main()
