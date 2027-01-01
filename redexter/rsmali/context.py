"""Explicit review of a string flowing into a unique adjacent invocation."""
import json
import re

from .discovery import _load, discover
from .model import Invalid, digest
from .parser import parse
from .partial import _STRING, _TYPE, literals
from .project import _file, _json
from .references import REG, check_string, clean_line, decode_string
from .tree import _describe, _save, inventory, staging

_CALL = re.compile(
    rf"invoke-(static|virtual|interface|direct|super)\s+\{{\s*"
    rf"({REG}(?:\s*,\s*{REG})*)\s*\}},\s*"
    rf"(L[\w$/-]+;->[\w$-]+\(((?:{_TYPE})*)\)(?:V|{_TYPE}))")


def _consumer(lines, index, reg):
    # Debug line markers and comments do not execute. Labels are barriers.
    for i in range(index + 1, len(lines)):
        line = clean_line(lines[i]).decode()
        if not line or re.fullmatch(r"\.line\s+[0-9]+", line):
            continue
        call = _CALL.fullmatch(line)
        if not call:
            return None
        regs = re.split(r"\s*,\s*", call[2])
        if len(regs) > 5 or regs.count(reg) != 1:
            return None
        types = re.findall(_TYPE, call[4])
        pos = int(call[1] != "static")
        result = None
        for arg, kind in enumerate(types):
            if pos < len(regs) and regs[pos] == reg and kind in (
                    "Ljava/lang/String;", "Ljava/lang/CharSequence;"):
                result = (call[3], arg)
            pos += 2 if kind in ("J", "D") else 1
        return result if pos == len(regs) else None
    return None


def _locate(doc, method, value, line):
    sites = literals(doc, method, for_review=True)
    lines = doc.source[method.span.start:method.span.end].splitlines()
    uses = {}
    for n, (span, token) in sites.items():
        if decode_string(token) != value:
            continue
        i = n - method.span.line
        reg = _STRING.fullmatch(clean_line(lines[i]).decode())[1]
        uses[n] = _consumer(lines, i, reg)
    if not uses.get(line):
        raise Invalid("expected an adjacent direct string argument")
    if list(uses.values()).count(uses[line]) != 1:
        raise Invalid("ambiguous call and argument")
    return sites[line][0], uses[line]


def _prepare(root, literal, reviewed, replacement):
    if not all(isinstance(x, str) for x in (literal, reviewed, replacement)) or literal == replacement:
        raise Invalid("expected a reviewed string change")
    token = check_string(json.dumps(replacement, ensure_ascii=False)).encode()
    report = discover(root, literal, limit=1, _reviewed=reviewed)
    if len(report["candidates"]) != 1:
        raise Invalid("stale or unknown reviewed candidate")
    site = report["candidates"][0]
    name = site["file"]
    doc = _load(root, name, site["source_sha256"])
    method = next(m for m in doc.methods if m.identity == site["method"])
    line = site["source_line"]
    span, use = _locate(doc, method, literal, line)
    if any(decode_string(t) == replacement for _, t in literals(doc, method, for_review=True).values()):
        raise Invalid("replacement already occurs in method")
    result = doc.source[:span.start] + token + doc.source[span.end:]
    changed = parse(result)
    updated = next(m for m in changed.methods if m.identity == method.identity)
    after, new_use = _locate(changed, updated, replacement, line)
    if new_use != use or after.start != span.start or after.end != span.start + len(token):
        raise Invalid("changed context after reparse")
    review = dict(id=reviewed, source_sha256=site["source_sha256"], source_line=line,
                  partition=site["partition"], context_sha256=digest(_json(site["context"])),
                  consumer=use[0], argument=use[1])
    plan = {"schema": 1, "method": method.identity, "from": literal, "to": replacement,
            "review": review}
    change = dict(file=name, start=span.start, end=span.end, line=line,
                  before=doc.source[span.start:span.end].decode(), after=token.decode())
    return plan, report["snapshot"], change, result


def context_plan(root, literal, reviewed, replacement):
    return _prepare(root, literal, reviewed, replacement)[0]


def apply_context(root, plan, out):
    if not isinstance(plan, dict) or not isinstance(plan.get("review"), dict):
        raise Invalid("expected context plan")
    expected, snapshot, change, result = _prepare(
        root, plan.get("from"), plan["review"].get("id"), plan.get("to"))
    if _json(expected) != _json(plan):
        raise Invalid("reviewed context does not match")
    info = _describe(root)
    if digest(_json(info)) != snapshot:
        raise Invalid("source changed during review")
    with staging(root, out) as temp:
        for folder in info["folders"]:
            (temp / folder).mkdir(parents=True, exist_ok=True)
        for name, item in info["files"].items():
            data = _file(root, name).read_bytes()
            if digest(data) != item["sha256"]:
                raise Invalid("source changed during export")
            _save(temp / name, result if name == change["file"] else data)
        if inventory(temp) != inventory(root):
            raise Invalid("inventory changed")
    return dict(token_edits=1, change=change)
