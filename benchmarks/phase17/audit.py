"""Second pass over private Colab artifacts, independent of the RSmali compiler."""
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess
from zipfile import ZipFile


def inventory(root):
    return {p.relative_to(root).as_posix(): sha256(p.read_bytes()).digest()
            for p in root.rglob('*.smali')}


def payload(path):
    with ZipFile(path) as z:
        names = [n for n in z.namelist() if not n.endswith('/')]
        if len(names) != len(set(names)):
            raise ValueError('duplicate entry')
        return {n: sha256(z.read(n)).digest() for n in names
                if not re.fullmatch(r'META-INF/(?:MANIFEST\.MF|[^/]+\.(?:RSA|DSA|EC|SF))', n, re.I)}


def check(apk, work, site):
    original = inventory(work/'input')
    if not original:
        raise ValueError('missing disassembly')
    source = payload(apk)
    evidence = {'exact': original == inventory(work/'noop-export')}
    if site:
        name, value = site
        before = (work/'input'/name).read_bytes()
        old = ('"'+value+'"').encode()
        if before.count(old) != 1:
            raise ValueError('ambiguous input')
    for case in ['direct','noop','request','wrong']:
        path = work/case/'test.apk'
        if not path.is_file():
            continue
        signed = subprocess.run(['apksigner', 'verify', path], capture_output=True).returncode == 0
        entries = payload(path)
        clean = entries.keys() == source.keys()
        for key in entries:
            if re.fullmatch(r'classes(?:[1-9][0-9]*)?\.dex', key):
                clean &= entries[key] == sha256((work/case/key).read_bytes()).digest()
            else:
                clean &= entries[key] == source.get(key)
        actual = inventory(work/case/'verify/smali')
        expected = original.copy()
        if case in ('request', 'wrong'):
            marker = b' [R17]' if case == 'request' else b' [W17]'
            expected[name] = sha256(before.replace(old, old[:-1]+marker+b'"')).digest()
        record = dict(signed_payload=signed and clean, strict=actual == expected)
        if case in ('request', 'wrong'):
            record['target'] = actual.get(name) == sha256(before.replace(old, old[:-1]+b' [R17]"')).digest()
            record['exported'] = inventory(work/(case+'-export')) == expected
        evidence[case] = record
    return evidence


def main():
    import google.colab
    root = Path('/content/p17b')
    if Path('/content/drive/MyDrive').exists():
        raise RuntimeError('Drive must be unmounted')
    sites = json.loads((root/'sites.json').read_text())
    results = {}
    for key, site in sites.items():
        results[key] = check(root/(key+'.apk'), root/key, site)
    (root/'audit.json').write_text(json.dumps(results, indent=2))
    print('Checked', len(results), 'inputs')


if __name__ == '__main__':
    main()
