"""Replay the private Phase 9 class edits and inspect the saved Colab APKs offline."""
import argparse
from html import escape
import json
from pathlib import Path
import shutil
from tempfile import mkdtemp
import webbrowser
import zipfile

from benchmarks.colab.inputs import digest, partition
from benchmarks.colab.translation import export, select_edit
from benchmarks.phase8.trial import ROOT, validate
from redexter.rsmali.editor import editor
from redexter.rsmali.references import decode_string
from redexter.rsmali.tree import Tree, create_tree
from redexter.rsmali.view import rows
from .compare import PIN

ARCHIVE = "01ce280146f9ba8f16296aebd6b0bb04570641c6d90c1bb3e6e08a92d971f2e2"
APPS = {7: "Lite", 9: "Pianoli", 14: "SudoQ", 19: "Hourly"}

PAGE = """<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>ReDexter · Phase 9 replay</title>
<style>
body{font:16px/1.55 system-ui;background:#111822;color:#e9eff8;margin:4% auto;padding:0 4%;max-width:1100px}
h1,h2{line-height:1.15}h1{font-size:clamp(30px,5vw,52px)}h2{margin-top:4px}
article{background:#1b2636;padding:24px;margin:24px 0;border-radius:16px;border:1px solid #33465d}
section{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(260px,100%),1fr));gap:12px}
pre{white-space:pre-wrap;overflow-wrap:anywhere;background:#0c131e;padding:16px;border-radius:10px}
small,a{color:#82e7cf}a{display:inline-block;margin:6px 24px 0 0}p{color:#c7d4e4}
</style><main><small>REDEXTER &nbsp; / &nbsp; PHASE 09</small>
<h1>Follow one string through each app</h1>
<p>Local replay · Each original class survived an unchanged export byte for byte.
One string was then edited. The RSmali view preserves unsupported instructions as raw Smali.</p>
<p>Saved Colab builds · The APK links contain the original Phase 9 edits. Editing a view here
does not rebuild them. All four APKs failed strict re-disassembly. Android behavior is untested.</p>"""


def replay_class(source, app, folder):
    edit = app["edits"]["request"]
    path = Path(partition(edit["dex"])) / "Target.smali"
    src = folder / "input"
    (src / path).parent.mkdir(parents=True)
    (src / path).write_bytes(source)
    create_tree(src, folder / "project")
    tree = Tree(folder / "project")
    export(src, tree, folder / "noop")
    if (folder / "noop" / path).read_bytes() != source:
        raise ValueError("unchanged export differs")
    result = export(src, tree, folder / "changed", edit)
    project, patch = select_edit(tree, edit)
    span = patch.span
    changed = (folder / "changed" / path).read_bytes()
    if (result["token_edits"] != 1 or decode_string(source[span.start:span.end].decode()) != edit["from"]
            or decode_string(patch.replacement.decode()) != edit["to"]
            or changed != source[:span.start] + patch.replacement + source[span.end:]):
        raise ValueError("unexpected change")
    (folder / "editor.html").write_text(editor([project]), encoding="utf8")
    view = project.view.read_text().split("\n")
    position = next(i for i, row in enumerate(rows(project.doc))
                    if row.span and row.span.line == span.line)
    return span.line, [source.decode().split("\n")[span.line-1], view[position],
                       changed.decode().split("\n")[span.line-1]]


def build(runs):
    baseline = runs / "phase8/20261231-phase8-run1/manifest.json"
    private = runs / "phase9"
    archive = private / "results9.zip"
    if digest(baseline) != PIN or digest(archive) != ARCHIVE:
        raise ValueError("Phase 9 archive or original manifest digest mismatch")
    apps = validate(baseline)
    folder = Path(mkdtemp(prefix="replay-", dir=private))
    cards = []
    with zipfile.ZipFile(archive) as bundle:
        retry = json.loads(bundle.read("retry/report.json"))
        if retry["manifest"] != PIN:
            raise ValueError("unrelated APK report")
        for index, title in APPS.items():
            app = apps[index-1]
            target = folder / str(index)
            line, snippets = replay_class((private / f"{index}.smali").read_bytes(), app, target)
            name = app["id"]
            apk = target / "edited.apk"
            with bundle.open("retry/" + name + ".apk") as src, apk.open("xb") as dest:
                shutil.copyfileobj(src, dest)
            if digest(apk) != retry["apps"][name]["apk_sha256"]:
                raise ValueError("saved APK digest mismatch")
            print(f"{title} · line {line} · unchanged bytes verified · one edit · saved APK hash verified")
            labels = ["Original Smali", "Edited RSmali", "Exported Smali"]
            columns = "".join(f"<div><small>{label}</small><pre>{escape(text)}</pre></div>"
                              for label, text in zip(labels, snippets, strict=True))
            cards.append(f'<article><small>LINE {line}</small><h2>{title}</h2>'
                         f'<section>{columns}</section><a href="{index}/editor.html#changed">Open editor</a>'
                         f'<a href="{index}/edited.apk" download="{title}-phase9.apk">Saved APK</a>'
                         f'<a href="{index}/project/">Workspace</a></article>')
    page = folder / "index.html"
    page.write_text(PAGE + "".join(cards) + "</main></html>", encoding="utf8")
    return page


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--no-open", action="store_true", help="print the report URI without opening it")
    args = parser.parse_args()
    try:
        page = build(ROOT / "runs")
    except FileNotFoundError as exc:
        parser.exit(1, f"Private Phase 9 file missing: {exc.filename}\nTry python3 -m redexter.rsmali demo\n")
    print("Offline replay only. No new APK build or device test.\n" + page.as_uri())
    if not args.no_open:
        webbrowser.open(page.as_uri())


if __name__ == "__main__":
    main()
