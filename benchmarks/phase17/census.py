"""Exploratory Phase 16 reach on the frozen inputs. No APK editing or assembly."""
import json
from pathlib import Path
import sys


def main():
    import google.colab
    root = Path('/content/p17b')
    if Path('/content/drive/MyDrive').exists():
        raise RuntimeError('Drive must be unmounted')
    sys.path.insert(0, str(root))
    from redexter.rsmali.arithmetic import eligible
    from redexter.rsmali.edits import compile_view
    from redexter.rsmali.parser import parse
    from redexter.rsmali.view import rows

    apps = json.loads((root/'apps.json').read_text())
    totals = []
    for i, app in enumerate(apps):
        source = root/str(i)/'input'
        prefix = app['package'].replace('.', '/') + '/'
        counts = dict(methods=0, straight_line=0, candidates=0, exact=0)
        for path in source.rglob('*.smali'):
            if not path.relative_to(source).as_posix().partition('/')[2].startswith(prefix):
                continue
            doc = parse(path.read_bytes())
            counts['methods'] += len(doc.methods)
            for method in doc.methods:
                if not eligible(method):
                    continue
                counts['straight_line'] += 1
                ins = method.code[-1]
                reg = ins.args[0]
                if not reg.startswith('v'):
                    continue
                counts['candidates'] += 1
                name = dict(method.aliases)[reg]
                lines = []
                for row in rows(doc):
                    if row.span == ins.span:
                        lines.append(f'    {name} = {name} + 0')
                    lines.append(row.text)
                result, patches = compile_view(doc, '\n'.join(lines).encode())
                expected = f'add-int/lit8 {reg}, {reg}, 0x0\n    '.encode()
                point = ins.span.start
                counts['exact'] += int(len(patches) == 1 and
                    result == doc.source[:point]+expected+doc.source[point:])
        totals.append(counts)
    print(json.dumps(totals))


if __name__ == '__main__':
    main()
