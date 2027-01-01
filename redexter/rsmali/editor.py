"""Generate an offline plan editor. No browser code ever writes the source tree."""
from __future__ import annotations

from base64 import b64encode
from hashlib import sha256
import json

from .model import digest
from .parser import parse
from .view import rows


def _entry(project):
    result, _ = project.compile()
    doc = project.doc
    source = doc.source.decode().split("\n")
    lines = []
    for number, (before, current) in enumerate(zip(rows(doc), rows(parse(result)), strict=True), 1):
        if not before.span:
            continue
        parts = []
        for old, new in zip(before.parts, current.parts, strict=True):
            if isinstance(old, str):
                parts.append(old)
            else:
                parts.append({"value": new.text, "original": old.text, "bits": old.bits,
                              "choices": [text for text, _ in old.choices]})
        n = before.span.line
        snippet = source[n-1].rstrip("\r")
        if before.kind == "projected":
            snippet = doc.source[before.span.start:before.span.end].decode().rstrip("\r\n")
        lines.append({"line": number, "method": before.method, "before": before.text,
                      "parts": parts, "sourceLine": n, "source": snippet})
    return {"file": project.name, "source_sha256": digest(doc.source), "lines": lines}


def editor(projects):
    data = json.dumps([_entry(p) for p in projects], ensure_ascii=True).replace("<", r"\u003c")
    checksum = b64encode(sha256(SCRIPT.encode()).digest()).decode()
    return (PAGE.replace("SCRIPT_HASH", checksum) + '<script type="application/json" id="data">'
            + data + "</script><script>" + SCRIPT + "</script></body></html>\n")


PAGE = """<!doctype html>
<html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'sha256-SCRIPT_HASH'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>ReDexter · Offline editor</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#f6f6f1;color:#152e32;font:15px system-ui}
header,main{padding:22px 4vw}header{background:#12363a;color:white}
header,nav,.tools{display:flex;align-items:center;gap:15px;flex-wrap:wrap}
header b{letter-spacing:2px}header span{color:#b2d2d0}header button{margin-left:auto}
h1{font-size:26px;margin:0 0 14px}p{line-height:1.5}label{font-weight:600}
input,select,button{font:inherit;border:1px solid #acbcb7;border-radius:6px;padding:8px;max-width:100%}
button{cursor:pointer;font-weight:650;background:white}button:disabled{opacity:.55;cursor:default}
#download{background:#bdf6ce;color:#12363a;border-color:#bdf6ce;padding:10px 18px}
#file{max-width:min(75vw,480px)}.tools{justify-content:space-between;margin:18px 0}
section{border:1px solid #ccd7ce;border-radius:10px;overflow:auto;background:white}
table{border-collapse:collapse;width:100%;text-align:left}
td,th{padding:7px 12px;border-bottom:1px solid #e4ebe5}th{background:#e4ebe5}
td:nth-child(odd){color:#637d78;text-align:right;width:4em}
td{white-space:pre;font:14px/1.6 monospace}td:last-child{color:#4a6061}
td input,td select{font:inherit;padding:2px 4px;background:#daf5e6;border-color:#89c2a7}
td input{width:8em}tr.changed{background:#fff2ce}tr.invalid{background:#ffdcd4}
#status{font-weight:650}#error{color:#90361d}#error:empty{display:none}
details{padding:16px 0}summary{cursor:pointer}pre{overflow:auto}
</style>
<body><header><b>REDEXTER</b><span>Offline editor</span>
<button id="download" disabled>Download edit plan</button></header>
<main><h1>Review and edit methods</h1>
<nav><label for="file">Source</label><select id="file"></select>
<label for="search">Method</label><input id="search" type="search" placeholder="Filter by name or descriptor"></nav>
<p>Green fields are editable. Gold rows have changed. The original source stays on the right.
Download the plan before closing. Python validates it during export.</p>
<div class="tools"><span id="status" role="status"></span>
<button id="undo">Undo last edit</button><button id="reset">Restore original file</button></div>
<p id="error" role="alert"></p>
<section><table><thead><tr><th>View</th><th>RSmali</th><th>Line</th><th>Original Smali</th></tr></thead>
<tbody id="lines"></tbody></table></section>
<details><summary>Changes across all files</summary><pre id="diff"></pre></details>
<noscript>Enable JavaScript to use this offline file.</noscript></main>
"""


SCRIPT = r"""
"use strict";
const el = id => document.getElementById(id);
const files = JSON.parse(el("data").textContent);
const historyStack = [];
const visible = new Map();
function node(tag, text) {
  const n = document.createElement(tag);
  if (text !== undefined) n.textContent = text;
  return n;
}
function valid(field) {
  if (!field.bits && !field.choices.length) {
    try {
      // Consume escape pairs so a literal backslash before an apostrophe survives.
      const text = JSON.parse(field.value.replace(/\\./g, pair => pair === "\\'" ? "'" : pair));
      return typeof text === "string" && field.value.trim() === field.value &&
        !field.value.includes("\\/") && !/[\0\uD800-\uDFFF]/u.test(text);
    } catch { return false; }
  }
  if (!field.bits) return field.choices.includes(field.value);
  const bound = 2 ** (field.bits-1);
  return /^(0|-?[1-9][0-9]{0,9})$/.test(field.value)
    && Number(field.value) >= -bound && Number(field.value) < bound;
}
function collect() {
  const edits = [], errors = [];
  for (const file of files) for (const row of file.lines) {
    const after = row.parts.map(p => typeof p === "string" ? p : p.value).join("");
    const bad = row.parts.find(p => typeof p !== "string" && !valid(p));
    if (bad) errors.push(file.file+" line "+row.line+(bad.bits ? " requires a signed "+bad.bits+"-bit integer." : " requires a quoted string."));
    if (visible.has(row)) visible.get(row).className = bad ? "invalid" : after !== row.before ? "changed" : "";
    if (after !== row.before) edits.push({file:file.file, source_sha256:file.source_sha256,
      method:row.method, line:row.line, before:row.before, after});
  }
  return {edits, errors};
}
function update() {
  const {edits, errors} = collect();
  el("status").textContent = visible.size+" visible rows · "+edits.length+" changed lines across "+files.length+" files";
  el("error").textContent = errors.join(" ");
  el("download").disabled = !!errors.length || !edits.length;
  el("undo").disabled = !historyStack.length;
  el("diff").textContent = edits.map(e => e.file+" #"+e.line+"\n- "+e.before+"\n+ "+e.after).join("\n\n");
}
function display() {
  const body = el("lines");
  body.replaceChildren();
  visible.clear();
  const query = el("search").value.toLowerCase();
  for (const row of files[el("file").selectedIndex].lines) {
    if (!row.method.toLowerCase().includes(query)) continue;
    const tr = node("tr"), code = node("td");
    visible.set(row, tr);
    for (const p of row.parts) {
      if (typeof p === "string") { code.append(p); continue; }
      const control = node(p.choices.length ? "select" : "input");
      if (p.bits) {
        const max = 2 ** (p.bits-1);
        control.title = "Integer from "+(-max)+" to "+(max-1);
      } else if (!p.choices.length) {
        control.title = "Double-quoted string";
        control.style.width = "25em";
      } else for (const value of p.choices) control.append(new Option(value,value));
      control.value = p.value;
      control.setAttribute("aria-label",row.method+" line "+row.line+(p.bits?" integer":" operator"));
      control.oninput = () => {
        historyStack.push([[p,p.value]]);
        p.value = control.value;
        update();
      };
      code.append(control);
    }
    tr.append(node("td",row.line),code,node("td",row.sourceLine),node("td",row.source));
    body.append(tr);
  }
  update();
}
files.forEach(file => el("file").append(new Option(file.file)));
el("file").onchange = display;
el("search").oninput = display;
el("undo").onclick = () => {
  for (const [p,value] of historyStack.pop() || []) p.value = value;
  display();
};
el("reset").onclick = () => {
  const changes = [];
  for (const row of files[el("file").selectedIndex].lines) for (const p of row.parts) {
    if (typeof p !== "string" && p.value !== p.original) {
      changes.push([p,p.value]); p.value = p.original;
    }
  }
  if (changes.length) historyStack.push(changes);
  display();
};
el("download").onclick = () => {
  const {edits, errors} = collect();
  if (errors.length || !edits.length) return;
  const data = JSON.stringify({schema:1,edits},null,2);
  const link = node("a");
  link.href = URL.createObjectURL(new Blob([data],{type:"application/json"}));
  link.download = "redexter-plan.json";
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href),1000);
};
display();
if (location.hash === "#changed") document.querySelector("tr.changed")?.scrollIntoView({block:"center"});
"""
