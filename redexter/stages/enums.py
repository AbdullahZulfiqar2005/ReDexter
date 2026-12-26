"""Restore explicit enum constants when JADX prints a final class with $VALUES."""
import re


def restore_enum(source: str, name: str, smali: str) -> str:
    if ".super Ljava/lang/Enum;" not in smali or " $VALUES = $values();" not in source:
        return source
    ident = re.escape(name)
    decl = f"public final class {name} {{"
    order = re.search(r"return new " + ident + r"\[\]\{([\w, ]+)\};", source)
    if not order or decl not in source:
        return source
    names = order[1].split(", ")
    pattern = r'(\w+) = new ' + ident + r'\("(\w+)", (\d+), ([^;()]+)\);'
    values = re.findall(pattern, source)
    if len(values) != len(names):
        return source
    constants = {}
    static = re.search(r"\n    static \{([^{}]+)\}", source)
    aliases = {}
    if static:
        for statement in static[1].split(";"):
            expr = statement.strip()
            if expr and not re.fullmatch(pattern, expr + ";"):
                m = re.fullmatch(r"\w+ (\w+) = (null|\d+)", expr)
                if not m:
                    return source
                aliases[m[1]] = m[2]
    for field, label, ordinal, args in values:
        if field != label or int(ordinal) >= len(names) or names[int(ordinal)] != field:
            return source
        args = ", ".join(aliases.get(part, part) for part in args.split(", "))
        constants[field] = f"{field}({args})"
    if set(constants) != set(names):
        return source
    if static:
        source = source.replace(static[0], "")
    source = re.sub(r"\n    public static final " + ident + r" \w+(?: = new [^;]+)?;", "", source)
    source = re.sub(r"\n    private static final /\* synthetic \*/ " + ident +
                    r"\[\] \$VALUES = \$values\(\);", "", source)
    for method in (r"\$values", "values", "valueOf"):
        source, n = re.subn(r"\n    (?:private|public) static [^\n]+ " + method +
                            r"\([^)]*\) \{\n        return [^;]+;\n    \}", "", source)
        if n != 1:
            raise ValueError(f"Unexpected synthetic enum method {name}.{method}")
    source = source.replace(name + "(String str, int i, ", name + "(")
    source = source.replace("        super(str, i);\n", "").replace("this(str, i, ", "this(")
    return source.replace(decl, f"public enum {name} {{\n    " +
                          ",\n    ".join(constants[n] for n in names) + ";")
