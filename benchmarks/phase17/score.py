"""Reconcile the frozen build reports with independently checked files."""
from collections import Counter
import json
from pathlib import Path
import sys


def summarize(report, audit):
    rows = report['rows']
    if len(rows) != 5 or report['runtime'] != 'untested':
        raise ValueError('expected five static trials')
    stats = Counter()
    methods = Counter()
    for i, row in enumerate(rows):
        other = audit.get(str(i), {})
        exact = row.get('exact') is True and row.get('reparsed') is True and other.get('exact') is True
        stats['exact'] += exact
        stats['classes'] += row.get('classes', 0)
        stats['target_found'] += row.get('target_found') is True
        methods.update(row.get('methods', {}))
        passed = exact
        for case in ('direct', 'noop', 'request', 'wrong'):
            item = row.get(case, {})
            checked = other.get(case, {})
            if any(item.get(k) is not v for k,v in checked.items()):
                raise ValueError(f'audit disagrees at {i} {case}')
            signed = item.get('assembled') is True and checked.get('signed_payload') is True
            strict = signed and checked.get('strict') is True and item.get('mismatches') == 0
            stats[case+'_signed'] += signed
            stats[case+'_strict'] += strict
            if case == 'wrong':
                stats['negative_control'] += (signed and checked.get('exported') is True
                                               and checked.get('target') is False)
                continue
            if case == 'request':
                matched = signed and checked.get('target') is True and checked.get('exported') is True
                stats['compiled_target'] += matched
                passed &= matched
            passed &= strict
        stats['all_controls_and_request_strict'] += passed
    return dict(enrolled=5, fixture=report.get('fixture') is True, counts=dict(stats), methods=dict(methods))


if __name__ == '__main__':
    print(json.dumps(summarize(*(json.loads(Path(p).read_bytes()) for p in sys.argv[1:])), indent=2))
