"""Generate an offline Field Trip report from the verified hosted artifact."""
from base64 import b64encode
from difflib import SequenceMatcher
from html import escape
import json
from pathlib import Path
import sys

from redexter.rsmali.edits import compile_view
from redexter.rsmali.view import render
from redexter.rsmali.parser import parse
from redexter.rsmali.view import rows
from scripts.trip_evidence import check

SECTIONS = [
    ("title", "Strings", "Keep the hash inside the quotes",
     "A hash inside a quoted string is part of the text. Outside the quotes it starts a comment. "
     "The compiler tracks the exact UTF-8 bytes between the opening and closing quotes.",
     "The prefix changes. The space at the end separates it from the score."),
    ("score", "Variables · objects · calls", "Give the trip a starting value",
     "v0 and v1 become result and temp1. Allocation and the constructor stay separate. "
     "The field write saves the number on the object. Each callResult belongs to the call directly above it.",
     "Only the starting value changes from 3 to 4. The class, field and method signatures stay fixed."),
    ("read", "Fields", "Read the same object back",
     "In an instance method, p0 is the current object. The field descriptor ends in I, "
     "so the read produces an integer. The view calls the receiver this.",
     "This method has no edit. It returns a different number because its caller stored a different value."),
    ("sum", "Loops · comparisons", "Count down to zero",
     "The branch exits when count is zero or negative. Otherwise the loop adds count to the running "
     "total, subtracts one and jumps back. The compiler checks that each register is defined on every incoming path.",
     "3 + 2 + 1 gives 6. Starting at 4 adds one more term and gives 10. The loop instructions stay identical."),
    ("bonus", "Switch tables", "Choose the bonus",
     "The compiler links the sparse table to the switch and shows each key beside its destination. "
     "An unmatched value continues to the next instruction. The table and targets are locked.",
     "The first path adds 1 to 6. The edited run reaches the other case, where 2 becomes 5. That gives 10 + 5 = 15."),
    ("<init>", "Fallback", "Leave unsupported code intact",
     "The class constructor calls its superclass. This subset can show a call to a newly allocated "
     "object’s constructor, but does not rewrite constructor bodies. The raw block makes that limit visible.",
     "No guessed Java and no replacement body. The original bytes pass through untouched."),
]


def snippet(doc, method, view=False):
    target = next(m for m in doc.methods if m.identity.split("->")[1].startswith(method + "("))
    if view:
        return [r.text for r in rows(doc) if r.method == target.identity and r.text.strip()]
    return [line for line in doc.source[target.span.start:target.span.end].decode().splitlines()
            if line.strip()]


def panel(title, lines, compare, kind):
    changed = {i for tag, a, b, _, _ in SequenceMatcher(None, lines, compare).get_opcodes()
               if tag != "equal" for i in range(a, b)}
    body = "".join('<span class="' + ("changed" if i in changed else "") + '">'
                   + escape(line) + "</span>" for i, line in enumerate(lines))
    return f'<div class="code {kind}"><h4>{title}</h4><pre>{body}</pre></div>'


def generate(root, run, dest):
    verification = check(root)
    docs = [parse((root / arm / "demo/Trip.smali").read_bytes()) for arm in ("control", "edited")]
    chapters = []
    nav = []
    for i, (key, category, heading, description, outcome) in enumerate(SECTIONS, 1):
        old, new = [snippet(d, key) for d in docs]
        source, after = [snippet(d, key, True) for d in docs]
        nav.append(f'<a href="#step{i}">{i:02} {escape(key)}</a>')
        panels = (panel("01 / Original Smali", old, new, "before")
                  + panel("02 / RSmali after editing", after, source, "view")
                  + panel("03 / Rebuilt Smali", new, old, "after"))
        chapters.append(f"""<article id="step{i}">
        <div class="number">{i:02} &nbsp; / &nbsp; {category}</div><h2>{heading}</h2>
        <p>{description}</p><div class="panels">{panels}</div><aside>{outcome}</aside>
        <details><summary>See the original RSmali view</summary>
        {panel("Before edits", source, after, "before")}</details></article>""")
    # A separate file-path example is never counted as device evidence.
    sample = Path(__file__).resolve().parents[1] / "fixtures/FileLabel/Label.smali"
    original = parse(sample.read_bytes())
    changed, _ = compile_view(original, render(original).replace(b"note.txt", b"map.txt"))
    edited = parse(changed)
    old, new = [snippet(doc, "filename") for doc in (original, edited)]
    source, after = [snippet(doc, "filename", True) for doc in (original, edited)]
    panels = (panel("01 / Original Smali", old, new, "before")
              + panel("02 / RSmali after editing", after, source, "view")
              + panel("03 / Rebuilt Smali", new, old, "after"))
    nav.append('<a href="#step7">07 File paths</a>')
    chapters.append(f"""<article id="step7"><div class="number">07 / Separate offline example</div>
        <h2>How a file path travels</h2><p>This extra fixture builds a java.io.File path
        and calls getName(). Its string literal changes from note.txt to map.txt.
        Neither operation reads, writes or renames the actual asset.</p>
        <div class="panels">{panels}</div>
        <aside>Tested as a text round trip only. This snippet is outside the Field Trip APK.</aside>
        <details><summary>See the original RSmali view</summary>
        {panel("Before edits", source, after, "before")}</details></article>""")
    phones = []
    hashes = []
    for name, values in verification["variants"].items():
        image = b64encode((root / (name + ".png")).read_bytes()).decode()
        phones.append(f"""<figure><img alt="{name} Android screenshot" src="data:image/png;base64,{image}">
        <figcaption>{name.title()}<strong>{escape(values['text'])}</strong></figcaption></figure>""")
        hashes.append(f"<p>{name.title()} DEX</p><code>{values['dex_sha256']}</code>")
    diff = escape((root / "changes.diff").read_text()).replace("\n \n", "\n&#32;\n")
    template = Path(__file__).with_name("trip_template.html").read_text()
    body = (template.replace("{{nav}}", "".join(nav)).replace("{{phones}}", "".join(phones))
            .replace("{{hashes}}", "".join(hashes)).replace("{{run}}", str(int(run)))
            .replace("{{diff}}", diff)
            .replace("{{chapters}}", "".join(chapters)))
    dest.write_text(body, encoding="utf-8")
    verification["run"] = int(run)
    dest.with_suffix(".json").write_text(json.dumps(verification, indent=2) + "\n")


if __name__ == "__main__":
    generate(Path(sys.argv[1]), sys.argv[2], Path(sys.argv[3]))
