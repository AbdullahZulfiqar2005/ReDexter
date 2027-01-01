"""Private follow-up to the four blocked Phase 8 requests. No target changes."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from benchmarks.colab.android import Android
from benchmarks.colab.translation import export
from benchmarks.phase8.trial import score, validate
from redexter.rsmali.tree import Tree, create_tree
from .compare import PIN, differences


def retry(tools, app, folder, out, record):
    apk = Path(app["apk"])
    record["stage"] = "inspect"
    meta = tools.inspect(apk, app)
    src = folder / "original"
    record["stage"] = "decode"
    tools.decode(apk, meta, src)
    record["stage"] = "import"
    create_tree(src, folder / "tree")
    tree = Tree(folder / "tree")
    record["stage"] = "export"
    dest = folder / "changed"
    result = export(src, tree, dest, app["edits"]["request"])
    if result["token_edits"] != 1:
        raise ValueError("expected one verified change")
    record["export"] = True
    record["stage"] = "assembly"
    output = folder / "assembly"
    output.mkdir()
    paths = tools.assemble(dest, meta, output)
    record["stage"] = "package"
    final, hashes = tools.package(apk, meta, paths, output, lambda key: record.update(stage=key))
    record.update(hashes)
    record["stage"] = "redecode"
    check = folder / "replay"
    check.mkdir()
    tools.decode(final, meta, check / "source")
    delta = differences(dest, check / "source")
    record.update(differences=delta, strict=not any(delta.values()))
    final.replace(out / (app["id"] + ".apk"))
    record["stage"] = "finished"


def main():
    import google.colab
    if Path.cwd() != Path("/content/p9") or Path("/content/drive/MyDrive").exists():
        raise RuntimeError("private Colab only")
    manifest = Path("manifest.json")
    previous = json.loads(Path("report.json").read_bytes())
    score(manifest, previous, PIN)
    out = Path("retry")
    out.mkdir()
    rows = {}
    with TemporaryDirectory() as tmp:
        tools = Android(Path(tmp))
        data = dict(manifest=PIN, tools=tools.prepare(), apps=rows)
        for app in sorted(validate(manifest), key=lambda a: a["size"]):
            name = app["id"]
            if previous["apps"][name]["variants"]["request"]["status"] != "blocked":
                continue
            rows[name] = row = {}
            print("starting", name[:5], flush=True)
            try:
                with TemporaryDirectory(dir=out) as work:
                    retry(tools, app, Path(work), out, row)
            except Exception as exc:
                row.update(error=str(exc)[:200])
            (out / "checkpoint").write_text(json.dumps(data, indent=2))
            (out / "checkpoint").replace(out / "report.json")
            print(name[:5], row["stage"], row.get("strict"), row.get("differences"), flush=True)


if __name__ == "__main__":
    main()
