"""Small, closed expression regions. Fallback retains every original instruction."""
from dataclasses import replace
import re

from .readability import joined
from .view import Field


def combine(first, last, *parts):
    return replace(first, span=joined(first.span, last.span), parts=parts, kind="projected")


def getter(rows):
    """One field or call, optionally followed by a zero-argument call and cast."""
    head, *body = rows
    if body and body[0].text.strip() == "// annotation Ldalvik/annotation/Signature;":
        body.pop(0)
    if not 2 <= len(body) <= 4 or any(r.kind != "projected" or len(r.parts) != 1 for r in body):
        return
    read = re.fullmatch(r"    (\w+) = (\w+\.[\w$]+(?:\(\))?)", body[0].text)
    if not read:
        return
    dest, value = read.groups()
    for r in body[1:-1]:
        step = re.fullmatch(r"    (\w+) = (\w+)(\.\w+\(\)| as [\w.$]+)", r.text)
        if not step or step[2] != dest or " as " in value:
            return
        dest = step[1]
        value += step[3]
    if body[-1].text != "    return " + dest:
        return
    title = head.text
    if " synthetic fn access$get" in title:
        title = re.sub(r" synthetic fn access\$get_?([\w]+)(?:\$p)?\(",
                       lambda m: " fn read" + m[1][0].upper() + m[1][1:] + "(", title)
    if " as " in value:
        expr, cast = value.rsplit(" as ", 1)
        simple = cast.split(".")[-1]
        if " -> " + simple + " {" in title:
            value = expr + " as " + simple
    return [replace(head, parts=(title,)), combine(rows[1], body[-1], "    return " + value)]


class Uncertain(Exception):
    pass


def need(condition):
    if not condition:
        raise Uncertain


def match(pattern, text):
    m = re.fullmatch(pattern, text)
    need(m)
    return m


def default_args(types, args):
    """Decode one Kotlin default mask. Only discard literal zero placeholders."""
    need(len(args) == len(types) and 2 < len(args) <= 33)
    need(types[-2] == "I" and args[-1] == "0" and args[-2].isdigit())
    mask = int(args[-2])
    need(0 < mask < 1 << (len(args)-2))
    result = []
    for i, arg in enumerate(args[:-2]):
        if mask & (1 << i):
            need(arg == "0")
            arg = "default"
        need(arg != "0")
        result.append(arg)
    return result


def _factory(rows, body, doc, ret):
    """Nullable factory with one protected arm, a blank-string guard and a shared return."""
    from .projection import CALL, SIGNATURE, typename, _TYPE
    head, *code = rows
    need(len(rows) < 100)
    need(ret.startswith("L") and "()" in head.text and "static " in head.text)
    need(all(r.kind in {"projected", "label"} for r in code))
    source = {s.line: line for s, line in body}
    text = [r.text.strip() for r in code]
    # The last twelve rows encode both success and exception paths.
    need(len(code) >= 23)
    result = match(r"(\w+) = 0", text[0])[1]
    start = match(r"([\w$-]+):", text[1])[1]
    end = match(r"([\w$-]+):", text[-12])[1]
    handler = match(r"catch ([\w.$]+) from ([\w$-]+) to ([\w$-]+) goto ([\w$-]+)", text[-11])
    need(handler[2] == start and handler[3] == end and text[-6] == "goto " + text[-2][:-1])
    need(text[-9] == "goto " + text[-7][:-1] and text[-5] == handler[4] + ":")
    labels = [start, end, text[-8][:-1], text[-7][:-1], handler[4], text[-2][:-1]]
    need(len(set(labels)) == 6 and [t for t in text if t.endswith(":")] == [s+":" for s in labels])
    need(text[-1] == "return " + result)
    err = match(r"(\w+) = caughtException", text[-4])[1]
    need(text[-3] == err + ".printStackTrace()" and err != result)
    need(len(code[2].parts) == 2 and isinstance(code[2].parts[1], Field))
    key = code[2].parts[1]
    need(not key.bits and not key.choices)
    tmp = text[2].split(" = ")[0]
    saved = match(r"(\w+) = (\w+)", text[3])
    need(saved[2] == tmp and text[4] == tmp + " = " + saved[1])
    need(len({tmp, saved[1], result}) == 3)
    need(text[5] == f"{tmp} = {tmp} as java.lang.CharSequence")
    need(text[6] == f"{tmp} = kotlin.text.StringsKt.isBlank({tmp})")
    need(text[7] == f"if {tmp} != zeroOrNull goto {labels[2]}")
    # Use a real debug-local declaration when available, never infer a name from a secret.
    move = source[code[3].span.line].split()[1].rstrip(",")
    debug = doc.source[code[3].span.end:code[4].span.start].decode()
    hint = re.search(r'\.local\s+' + re.escape(move) + r',\s*"([a-z][a-zA-Z0-9_]*)":Ljava/lang/String;', debug)
    name = hint[1] if hint and hint[1] not in {"return","if","try","val","default","null","error","catch"} else "input"
    values = {result: "0", saved[1]: name}
    output = [replace(head, parts=(head.text.replace(" -> " + typename(ret).split(".")[-1] + " {",
                                                       " -> " + typename(ret).split(".")[-1] + "? {"),)),
              combine(code[0], code[1], "    try {"),
              combine(code[2], code[3], f"        val {name} = ", key),
              combine(code[4], code[7], f"        if ({name}.isBlank()) return null")]
    allocated = match(r"(\w+) = allocate ([\w.$]+)", text[8])
    obj, owner = allocated.groups()
    need(owner == typename(ret) and obj not in values and text[-10] == result + " = " + obj)
    # Only accept simple constants, an empty lambda constructor, and static default calls.
    # Keep call evaluation order. Every computed argument must be consumed exactly once.
    pending = set()
    for i in range(9, len(code)-13):
        r = code[i]
        dest, sep, rhs = text[i].partition(" = ")
        need(sep and dest not in {result, obj} and dest not in pending)
        if rhs.isdigit() and len(r.parts) == 1:
            values[dest] = rhs
        elif len(r.parts) == 2 and isinstance(r.parts[1], Field) and not r.parts[1].bits and not r.parts[1].choices:
            need(dest != name and dest not in values)
            output.append(replace(r, parts=(f"        val {dest} = ", r.parts[1])))
            values[dest] = dest
        elif re.fullmatch(r"new [\w.$]+\(\)", rhs):
            values[dest] = "new " + rhs.split(".")[-1]
            pending.add(dest)
        else:
            call = CALL.fullmatch(source[r.span.line])
            need(call and call[1] == "static")
            sig = SIGNATURE.fullmatch(call[5])
            need(sig and sig[1].endswith("$default"))
            args = match(r"[\w.$]+\(([\w, ]+)\)", rhs)[1].split(", ")
            need(all(args.count(k) == 1 for k in pending))
            types = re.findall(_TYPE, sig[2])
            need(types[-1] == "Ljava/lang/Object;")
            shown = default_args(types, [values[k] for k in args])
            pending.clear()
            values[dest] = sig[1].removesuffix("$default") + "(" + ", ".join(shown) + ")"
            pending.add(dest)
    call = CALL.fullmatch(source[code[-13].span.line])
    need(call and call[1] == "direct" and call[4] == ret)
    sig = SIGNATURE.fullmatch(call[5])
    need(sig and sig[1] == "<init>" and sig[3] == "V")
    types = re.findall(_TYPE, sig[2])
    need(types[-1] == "Lkotlin/jvm/internal/DefaultConstructorMarker;")
    args = match(re.escape(obj) + r"\.init\(([\w, ]+)\)", text[-13])[1].split(", ")
    need(all(args.count(k) == 1 for k in pending))
    shown = default_args(types, [values[k] for k in args])
    output.append(combine(code[8], code[-13], "        return " + owner.split(".")[-1] + "("))
    # A run of explicit Kotlin mask defaults carries no writable operands.
    compact = []
    for arg in shown:
        if arg == "default" and compact and compact[-1].startswith("default"):
            count = int(compact[-1].split()[-1]) if " × " in compact[-1] else 1
            compact[-1] = f"default × {count+1}"
        else:
            compact.append(arg)
    for i, arg in enumerate(compact):
        output.append(combine(code[-13], code[-13], "            " + arg + ("," if i+1 < len(compact) else "")))
    output += [combine(code[-12], code[-12], "        )"),
               combine(code[-11], code[-4], "    } catch (error: " + handler[1].split(".")[-1] + ") {"),
               combine(code[-3], code[-3], "        error.printStackTrace()"),
               combine(code[-2], code[-1], "        return null"),
               combine(code[-1], code[-1], "    }")]
    return output


def expressions(rows, body, doc, ret):
    reduced = getter(rows)
    if reduced:
        return reduced
    if len(rows) >= 24 and rows[-11].text.startswith("    catch "):
        try:
            return _factory(rows, body, doc, ret)
        except (Uncertain, KeyError, IndexError, ValueError):
            pass
    return terminal_returns(chain(blank_guards(rows)))


def terminal_returns(rows):
    """Inline a single-use result immediately returned on the same straight-line path."""
    if any(r.kind in {"raw", "data"} or r.text.startswith("    catch ") for r in rows):
        return rows
    out = []
    for row in rows:
        if (row.kind == "projected" and row.text.startswith("    return ") and out
                and out[-1].kind == "projected" and isinstance(out[-1].parts[0], str)):
            dest = row.text[11:]
            prefix = "    " + dest + " = "
            prev = out[-1]
            if dest.isidentifier() and prev.parts[0].startswith(prefix):
                expr = prev.parts[0][len(prefix):]
                if not expr.startswith("allocate "):
                    out[-1] = combine(prev, row, "    return " + expr, *prev.parts[1:])
                    continue
        out.append(row)
    # Both arms terminate, with no external entry into either arm.
    from .blocks import BRANCH, INVERSE
    if len(out) >= 5:
        branch, yes, label, no = out[-4:]
        match = BRANCH.fullmatch(branch.text)
        if (match and label.kind == "label" and label.text == "    " + match[4] + ":"
                and all(r.kind == "projected" and r.text.startswith("    return ") for r in (yes, no))
                and not any(r.kind == "label" or "goto " in r.text for r in out[:-4])):
            condition = f"({match[1]} {INVERSE[match[2]]} {match[3]})"
            return out[:-4] + [combine(branch, no, "    return " + condition + " ? ",
                                       yes.parts[0][11:], *yes.parts[1:], " : ",
                                       no.parts[0][11:], *no.parts[1:])]
    return out


def chain(rows):
    """Combine adjacent redefinitions with a single read of the overwritten slot."""
    out = []
    for r in rows:
        if (not out or r.kind != "projected" or out[-1].kind != "projected"
                or len(r.parts) != 1 or len(out[-1].parts) != 1 or '"' in r.text or '"' in out[-1].text):
            out.append(r)
            continue
        prev = out[-1]
        dest, sep, value = prev.text.strip().partition(" = ")
        if (not sep or not dest.isidentifier() or len(value) > 110
                or not r.text.startswith("    " + dest + " = ")
                or not re.match(r"[\w$]+(?:[.(]|$)", value) or value.startswith("allocate ")):
            out.append(r)
            continue
        expr = r.text.split(" = ", 1)[1]
        if expr.startswith(dest + ".") and re.fullmatch(r"\.\w+\(\)", expr[len(dest):]):
            replacement = value + expr[len(dest):]
        elif expr.startswith(dest + " as "):
            replacement = "(" + value + " as " + expr.split(" as ")[1].split(".")[-1] + ")"
        else:
            call = re.fullmatch(r"([\w.$]+)\((\w+)(, [\w, ]+)?\)", expr)
            if not call or call[2] != dest or dest in (call[3] or "").split(", ") or call[1].split(".")[0] == dest:
                out.append(r)
                continue
            replacement = call[1] + "(" + value + (call[3] or "") + ")"
        out[-1] = combine(prev, r, f"    {dest} = {replacement}")
    return out


def blank_guards(rows):
    """Recover a Kotlin String.isBlank predicate only when the temporary is dead."""
    if any(r.kind in {"raw", "data"} or r.text.startswith("    catch ") for r in rows):
        return rows
    out = []
    for i, row in enumerate(rows):
        cond = re.fullmatch(r"    if (\w+) (==|!=) zeroOrNull goto ([\w$-]+)", row.text)
        if not cond or len(out) < 3:
            out.append(row)
            continue
        slot = cond[1]
        move, cast, call = out[-3:]
        origin = re.fullmatch(r"    (\w+) = (\w+)", move.text)
        if (not origin or origin[1] != slot or origin[2] == slot
                or cast.text != f"    {slot} = {slot} as java.lang.CharSequence"
                or call.text != f"    {slot} = kotlin.text.StringsKt.isBlank({slot})"
                or not re.search(r"\b" + re.escape(origin[2]) + r": String\b", rows[0].text)
                or i+2 >= len(rows) or rows[i+1].text != "    return"
                or rows[i+2].text != "    " + cond[3] + ":"
                or sum(r.text.endswith(" goto " + cond[3]) for r in rows) != 1
                or any(r.text.strip() == "goto " + cond[3] for r in rows)
                or any(r.kind == "label" or "goto " in r.text for r in rows[i+3:])
                or any(r.kind == "label" or "goto " in r.text for r in out)):
            out.append(row)
            continue
        # The first later occurrence must be a write with no self-reference.
        later = next((r.text.strip() for r in rows[i+3:] if re.search(r"\b"+slot+r"\b", r.text)), "")
        if later and (not later.startswith(slot + " = ") or re.search(r"\b"+slot+r"\b", later.split(" = ", 1)[1])):
            out.append(row)
            continue
        test = ("!" if cond[2] == "!=" else "") + origin[2] + ".isBlank()"
        return out[:-3] + [combine(move, rows[i+2], "    if (" + test + ") return")] + rows[i+3:]
    return out
