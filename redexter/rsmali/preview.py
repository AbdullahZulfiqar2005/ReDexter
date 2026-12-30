"""Generate an offline, script-free comparison of a validated view and its export."""
from html import escape

from .model import Document
from .view import Field, rows

HEADER = """<!doctype html>
<html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'">
<title>ReDexter · Source comparison</title>
<style>
body{background:#101c25;color:#ebf3f4;font:16px system-ui;margin:4vw}
b{color:#80ded0;letter-spacing:.14em}h1{font-size:1.6rem;overflow-wrap:anywhere}
p{color:#b2c6d2}section{overflow:auto;border:1px solid #3e515e;border-radius:10px}
table{width:100%;border-collapse:collapse;text-align:left}
th,td{padding:.48rem .9rem}th{background:#243945}td{border-top:1px solid #253744}
td:nth-child(odd){text-align:right;color:#91a8b6}code{white-space:pre;font-size:.9rem}
mark{background:#164c4c;color:#9df8e4;border-radius:3px;padding:0 .12em}
tr:hover,tr:target{background:#354758}a{color:inherit}small{color:#ffd388}
</style><body><b>REDEXTER / RSMALI</b>
"""


def comparison(doc: Document, result: Document) -> str:
    original = doc.source.decode().split("\n")
    emitted = result.source.decode().split("\n")
    parts = [HEADER, f"<h1>{escape(doc.owner)}</h1>",
             "<p>Read-only preview. Edit <mark>highlighted tokens</mark> in the .rsm file. "
             "Select a view line number to link to it. Only mapped lines appear here.</p>",
             "<section><table><tr><th>View</th><th>RSmali</th><th>Source</th>"
             "<th>Original Smali</th><th>Proposed changes</th></tr>"]
    for i, row in enumerate(rows(result), 1):
        if not row.span:
            continue
        text = "".join(f"<mark>{escape(p.text)}</mark>" if isinstance(p, Field)
                       else escape(p) for p in row.parts)
        n = row.span.line
        before = original[n-1].rstrip("\r")
        after = emitted[n-1].rstrip("\r")
        change = escape(after) if before != after else ""
        parts.append(f'<tr id="v{i}"><td><a href="#v{i}">{i}</a></td><td><code>{text}</code></td>'
                     f'<td>{n}</td><td><code>{escape(before)}</code></td>'
                     f'<td><small><code>{change}</code></small></td></tr>')
    return "\n".join(parts) + "</table></section></body></html>\n"
