"""Conservative display folds for projected code. Original operands remain authoritative."""
import re
from dataclasses import replace

from .model import Span

LAMBDA = re.compile(r"([A-Za-z_][\w]*?)((?:\$lambda\$\d+)+)")
TYPE_NAME = re.compile(r"\b(?:[a-z_]\w*\.)+([A-Z]\w*(?:\$[A-Z]\w*)*)")
UNIT = re.compile(r"sget-object\s+([vp]\d+),\s*Lkotlin/Unit;->INSTANCE:Lkotlin/Unit;")
CHECK = "kotlin.jvm.internal.Intrinsics.checkNotNullParameter"


def signature(header, name):
    """Shorten qualified types in the signature only, keeping ambiguous names distinct."""
    types = {}
    for m in TYPE_NAME.finditer(header):
        types.setdefault(m[1].replace("$", ""), set()).add(m[0])

    def short(m):
        simple = m[1].replace("$", "")
        return simple if len(types[simple]) == 1 else m[0]

    header = TYPE_NAME.sub(short, header)
    match = LAMBDA.fullmatch(name)
    if match:
        suffix = "_".join(re.findall(r"\d+", match[2]))
        alias = match[1].removesuffix("_delegate") + "Lambda" + suffix
        header = header.replace("fn " + name + "(", "fn " + alias + "(", 1)
    return header


def joined(first, last):
    return Span(first.start, last.end, first.line)


def simplify(rows, body, return_type):
    """Fold only adjacent, single-consumer operands with provable end of life."""
    from .view import Field
    if not body:
        return rows
    index = {span.line: i for i, (span, _) in enumerate(body)}
    has_handlers = any(line.startswith(".catch") for _, line in body)
    out = []
    skip = False
    for n, row in enumerate(rows):
        if skip:
            skip = False
            continue
        i = index.get(row.span.line) if row.span else None
        if i is None or row.kind != "projected" or i + 1 >= len(body) or n+1 >= len(rows):
            out.append(row)
            continue
        span, line = body[i]
        end, following = body[i+1]
        other = rows[n+1]
        if other.kind != "projected" or other.span != end:
            out.append(row)
            continue
        unit = UNIT.fullmatch(line)
        if (unit and return_type == "Lkotlin/Unit;" and following.split() == ["return-object", unit[1]]):
            out.append(replace(row, span=joined(span, end), parts=("    return Unit",)))
            skip = True
            continue
        if (has_handlers or len(row.parts) != 2 or not isinstance(row.parts[1], Field)
                or not line.startswith("const-string") or not following.startswith("invoke-")):
            out.append(row)
            continue
        reg = line.split()[1].split(",")[0]
        name = row.parts[0].strip().removesuffix(" =")
        # Continuing execution must overwrite this register before any further read.
        j = i+2
        while j < len(body) and body[j][1] == "nop":
            j += 1
        if j == len(body) or not (body[j][1] == "return-void" or re.match(
                rf"(?:const-string(?:/jumbo)?|sget-object|move-object(?:/from16|/16)?)\s+{reg},", body[j][1])):
            out.append(row)
            continue
        if body[j][1].startswith("move-object"):
            if (n+2 >= len(rows) or rows[n+2].span != body[j][0]
                    or not rows[n+2].text.startswith(f"    {name} = ")
                    or rows[n+2].text.endswith(" = " + name)):
                out.append(row)
                continue
        call = other.text.strip()
        # Keep the original checked Kotlin argument and the mapped diagnostic string.
        check = re.fullmatch(re.escape(CHECK) + r"\((\w+), " + re.escape(name) + r"\)", call)
        use = re.fullmatch(r"(\w+)\.([A-Za-z_]\w*)\(" + re.escape(name) + r"\)", call)
        if check and check[1] != name:
            prefix = f"requireNotNull({check[1]}, "
        elif use and use[1] != name:
            prefix = f"{use[1]}.{use[2]}("
        else:
            out.append(row)
            continue
        out.append(replace(row, span=joined(span, end), parts=("    " + prefix, row.parts[1], ")")))
        skip = True
    return out


def wrap_header(rows):
    """Split long argument lists on field boundaries without splitting literals."""
    header = rows[0]
    if len(header.text) <= 118 or ", " not in header.text:
        return rows
    prefix, sep, rest = header.text.partition("(")
    params, close, tail = rest.partition(")")
    if not sep or not close or ", " not in params:
        return rows
    args = params.split(", ")
    lines = [prefix + "("] + [
        "    " + arg + ("," if i+1 < len(args) else "") for i, arg in enumerate(args)
    ] + [")" + tail]
    return [replace(header, parts=(line,)) for line in lines] + rows[1:]
