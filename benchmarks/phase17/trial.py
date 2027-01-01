"""Private Colab build pilot. Save only reviewed aggregate evidence outside the VM."""
from collections import Counter
import json
from pathlib import Path
import re

from benchmarks.colab.android import Android
from benchmarks.colab.inputs import digest
from redexter.rsmali.edits import compile_view
from redexter.rsmali.parser import parse
from redexter.rsmali.tree import Tree, inventory
from redexter.rsmali.view import render


def hashes(root):
    return {name: digest(root / name) for name in inventory(root)[1]}


def target(src, package):
    """First ASCII multiword text in the package, before any view is generated."""
    prefix = package.replace('.', '/') + '/'
    for name in inventory(src)[1]:
        if not name.endswith('.smali') or not name.partition('/')[2].startswith(prefix):
            continue
        data = (src / name).read_bytes()
        for hit in re.finditer(rb'(?m)^\s*const-string(?:/jumbo)? [vp]\d+, "([A-Za-z][A-Za-z .,!?-]{3,79})"$', data):
            text = hit[1]
            if re.search(rb'[A-Za-z] [A-Za-z]', text) and data.count(b'"'+text+b'"') == 1:
                return name, text
    return None


def changed(src, name, value, suffix):
    return (src / name).read_bytes().replace(b'"'+value+b'"', b'"'+value+suffix+b'"')


def rebuild(tools, apk, meta, src, work, row, expected=None):
    work.mkdir()
    paths = tools.assemble(src, meta, work)
    row['assembled'] = True
    final, info = tools.package(apk, meta, paths, work, lambda step: None)
    row['signed_payload'] = True
    check = work / 'verify'
    check.mkdir()
    tools.decode(final, info, check/'smali')
    actual = hashes(check/'smali')
    wanted = hashes(src)
    row['mismatches'] = sum(actual.get(n) != wanted.get(n) for n in actual.keys() | wanted.keys())
    row['strict'] = actual == wanted
    if expected:
        name, data = expected
        row['target'] = (check/'smali'/name).read_bytes() == data


def inspect(work, apk, app):
    work.mkdir()
    tools = Android(work)
    tools.prepare()
    meta = tools.inspect(apk, app)
    src = work/'input'
    tools.decode(apk, meta, src)
    site = target(src, app['package'])
    return tools, meta, src, site


def evaluate(work, apk, prepared, row, wrong):
    tools, meta, src, site = prepared
    stats = Counter()
    tree = Tree.generate(src, work/'project', stats=stats, profile={})
    row.update(classes=len(tree.classes), methods=dict(stats), target_found=bool(site))
    noop = work/'noop-export'
    row['exact'] = tree.write(noop) == 0 and hashes(src) == hashes(noop)
    # Also exercise the parser and compiler without the unchanged-file shortcut.
    row['reparsed'] = all(output == tree.original(name) and not patches
                           for name in tree.classes
                           for output, patches in [tree.select(name).compile()])
    cases = ['direct', 'noop', 'request'] + (['wrong'] if wrong else [])
    for case in cases:
        item = row[case] = {}
        try:
            source = src if case == 'direct' else noop
            expected = None
            if case in ('request', 'wrong'):
                if not site:
                    item['blocked'] = 'no_target'
                    continue
                name, value = site
                view = tree.select(name).view
                old = b'"' + value + b'"'
                base = render(parse((src/name).read_bytes()))
                if base.count(old) != 1:
                    item['blocked'] = 'ambiguous'
                    continue
                marker = b' [R17]' if case == 'request' else b' [W17]'
                view.write_bytes(base.replace(old, old[:-1]+marker+b'"'))
                source = work/(case+'-export')
                if tree.write(source) != 1:
                    raise ValueError('expected exactly one patch')
                tree.verify(source)
                if (source/name).read_bytes() != changed(src, name, value, marker):
                    raise ValueError('unexpected patch')
                item['exported'] = True
                expected = name, changed(src, name, value, b' [R17]')
            rebuild(tools, apk, meta, source, work/case, item, expected)
        except Exception as exc:
            item['error'] = type(exc).__name__
            (work/(case+'.log')).write_text(str(exc))


def arithmetic(root):
    raw = (root/'Counter.smali').read_bytes()
    doc = parse(raw)
    view = render(doc).replace(b'result = a + b', b'result = b * 3\n    result = result + a')
    data, patches = compile_view(doc, view)
    expected = raw.replace(b'add-int v0, p0, p1', b'mul-int/lit8 v0, p1, 0x3\n    add-int v0, v0, p0')
    if len(patches) != 2 or data != expected:
        raise ValueError('fixture mismatch')
    src = root/'fixture'
    src.mkdir()
    (src/'Counter.smali').write_bytes(data)
    tools = Android(root)
    tools.smali('assemble', src, root/'test.dex')
    tools.smali('disassemble', root/'test.dex', root/'roundtrip')
    code = next((root/'roundtrip').rglob('Counter.smali')).read_bytes()
    body = code.split(b'calculate(II)I', 1)[1].split(b'.end method', 1)[0]
    return [s.strip() for s in body.splitlines() if s.strip() and not s.strip().startswith(b'.')] == [
        b'mul-int/lit8 v0, p1, 0x3', b'add-int v0, v0, p0', b'return v0']


def main():
    import google.colab
    root = Path.cwd()
    if root != Path('/content/p17b') or Path('/content/drive/MyDrive').exists():
        raise RuntimeError('private CPU Colab required')
    apps = json.loads((root/'apps.json').read_bytes())
    if len(apps) != 5 or len({a['package'] for a in apps}) != 5:
        raise ValueError('cohort mismatch')
    rows = [{} for app in apps]
    prepared = {}
    for i, app in enumerate(apps):
        try:
            prepared[i] = inspect(root/str(i), root/f'{i}.apk', app)
        except Exception as exc:
            rows[i]['error'] = type(exc).__name__
            (root/f'{i}.log').write_text(str(exc))
    sites = {i: (v[-1][0], v[-1][1].decode()) if v[-1] else None for i,v in prepared.items()}
    (root/'sites.json').write_text(json.dumps(sites))
    report = dict(rows=rows, runtime='untested')
    try:
        report['fixture'] = arithmetic(root)
    except Exception as exc:
        report['fixture'] = type(exc).__name__
        (root/'fixture.log').write_text(str(exc))
    for i, value in prepared.items():
        try:
            evaluate(root/str(i), root/f'{i}.apk', value, rows[i], i == next((j for j in sites if sites[j]), None))
        except Exception as exc:
            rows[i]['error'] = type(exc).__name__
            (root/f'{i}.log').write_text(str(exc))
        print(i, rows[i], flush=True)
    (root/'results.json').write_text(json.dumps(report, indent=2))
    print('fixture', report['fixture'])


if __name__ == '__main__':
    main()
