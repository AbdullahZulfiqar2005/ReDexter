"""Compact failure evidence. A failed task without diagnostics is never clean."""
import re
from collections import Counter
from redexter.analysis.javac_parser import parse_javac_output


def classify(build):
    text = build.combined_output
    errors = parse_javac_output(text)
    groups = Counter()
    for d in errors:
        if "does not exist" in d.message:
            groups[d.message] += 1
        elif d.symbol:
            groups[d.symbol] += 1
        else:
            groups[d.message] += 1
    if build.ok:
        kind = "ok"
    elif build.exit_code == 124:
        kind = "timeout"
    elif re.search("Could not (resolve|find|download)|requires .*Android Gradle plugin|AAR metadata", text):
        kind = "dependency"
    elif errors:
        kind = "java"
    elif re.search("resource linking failed|Duplicate value for resource|Manifest merger failed", text) or "Resources" in build.task:
        kind = "resources"
    elif "assemble" in build.task:
        kind = "packaging"
    else:
        kind = "infrastructure_or_unknown"
    return dict(kind=kind, task=build.task, seconds=build.seconds, exit_code=build.exit_code,
                errors=len(errors), capped=len(errors) >= 2000 or bool(re.search(r"only showing the first|use -Xmaxerrs", text)),
                first_error=build.first_error_line(), groups=dict(groups.most_common(25)),
                log=build.log_path.name if build.log_path else None)
