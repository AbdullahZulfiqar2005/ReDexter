"""Recover single-entry straight-line blocks while retaining original token spans."""
from collections import Counter
from dataclasses import replace
import re

BRANCH = re.compile(r"    if (\w+) (==|!=|<=|>=|<|>) (\w+) goto ([\w$-]+)")
INVERSE = {"==": "!=", "!=": "==", "<": ">=", ">": "<=", "<=": ">", ">=": "<"}


def structure(rows):
    # Fold inner regions first, then allow enclosing single-entry regions.
    if not any(r.kind == "label" for r in rows):
        return rows
    for _ in range(8):
        updated = _fold(rows)
        if updated is rows or not any(a.kind == "label" and a.text.strip().endswith(":")
                                      for a in updated) or updated == rows:
            return updated
        rows = updated
    return rows


def _fold(rows):
    # Unknown instructions, exception handlers and payloads can introduce hidden edges.
    if any(r.kind in {"data", "raw"} or r.text.startswith("    catch ") for r in rows):
        return rows
    labels = {}
    refs = Counter()
    edges = {}
    for i, row in enumerate(rows):
        if row.kind == "label":
            name = row.text.strip()[:-1]
            if name in labels:
                return rows
            labels[name] = i
        elif row.text.startswith("    goto ") or BRANCH.fullmatch(row.text):
            target = row.text.rsplit(" ", 1)[1]
            refs[target] += 1
            edges[i] = target
    if refs.keys() - labels.keys():
        return rows
    # The next control boundary after each row. No jumps into a folded arm.
    boundary = len(rows)
    following = {}
    for i in reversed(range(len(rows))):
        following[i] = boundary
        if i in edges or rows[i].kind == "label":
            boundary = i

    def indent(start, end):
        return [replace(r, parts=("    ", *r.parts)) for r in rows[start:end]]

    result = []
    i = 0
    while i < len(rows):
        row = rows[i]
        if row.kind == "label":
            name = row.text.strip()[:-1]
            end = following[i]
            if end > i + 1 and refs[name] == 1 and edges.get(end) == name:
                back = BRANCH.fullmatch(rows[end].text)
                if back:
                    condition = " ".join(back.groups()[:3])
                    result.extend([replace(row, kind="projected", parts=("    do {",)),
                                   *indent(i+1, end),
                                   replace(rows[end], parts=(f"    }} while ({condition})",))])
                    i = end + 1
                    continue
        branch = BRANCH.fullmatch(row.text)
        if branch and refs[branch[4]] == 1:
            a, op, b, target = branch.groups()
            condition = f"({a} {INVERSE[op]} {b})"
            end = labels[target]
            jump = following[i]
            def block(text):
                return replace(row, parts=("    " + text + " " + condition + " {",))
            close = replace(rows[end], kind="projected", parts=("    }",))
            if jump == end and end > i + 1:
                result.extend([block("if"), *indent(i+1, end), close])
                i = end + 1
                continue
            if jump == end - 1 and jump > i + 1 and rows[jump].text.startswith("    goto "):
                dest = edges[jump]
                finish = labels[dest]
                if refs[dest] == 1 and finish == i-1 and result and result[-1].kind == "label":
                    result.pop()
                    result.extend([block("while"), *indent(i+1, jump), close])
                    i = end + 1
                    continue
                if refs[dest] == 1 and finish == following[end] and finish > end + 1:
                    otherwise = replace(rows[end], kind="projected", parts=("    } else {",))
                    result.extend([block("if"), *indent(i+1, jump), otherwise,
                                   *indent(end+1, finish), replace(rows[finish], kind="projected", parts=("    }",))])
                    i = finish + 1
                    continue
        result.append(row)
        i += 1
    return result
