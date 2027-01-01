import json
from pathlib import Path
from types import SimpleNamespace
import zipfile

import pytest

from redexter import apk, apk_session, apk_worker


def test_partition_cache_isolation(tmp_path):
    class Tools:
        def decode(self, apk, meta, root):
            root.mkdir()
            for name in meta['dex']:
                folder = root / apk_worker.partition(name)
                folder.mkdir()
                (folder / 'A.smali').write_bytes(b'original')

    def decode(i, names):
        job = tmp_path / str(i)
        job.mkdir()
        return apk_worker.cached_decode(Tools(), None, names, job/'src', tmp_path)

    names = {'classes.dex': 'abc'}
    assert decode(1, names) == 0
    (tmp_path/'1/src/smali/A.smali').write_bytes(b'edited')
    assert decode(2, {**names, 'classes2.dex': 'def'}) == 1
    assert (tmp_path/'2/src/smali/A.smali').read_bytes() == b'original'
    (tmp_path/'abc/src/A.smali').write_bytes(b'corrupted')
    with pytest.raises(ValueError, match="cached disassembly"):
        decode(3, names)


def test_session_lifecycle(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    apk_file = Path('demo.apk')
    apk_file.write_bytes(b'original')
    args = SimpleNamespace(file=apk_file, session='demo', close_session=False,
                           mode='incremental', dex=None, project=None, replace=['a','b'], plan=None)
    calls = []

    def call(session, action, *values, **kwargs):
        calls.append(action)
        if action == 'upload':
            with zipfile.ZipFile(values[0]) as z:
                assert ('input.apk' in z.namelist()) == (calls.count('upload') == 1)
        if action == 'exec':
            compile(values[1].read_text(), 'start.py', 'exec')
            return 'REDEXTER_STATE=' + json.dumps(dict(stage='finished', timings={}, sha256=apk.digest(apk_file)))
        if action == 'download':
            values[1].write_bytes(b"bad" if calls.count("download") == 1 else apk_file.read_bytes())

    monkeypatch.setattr(apk_session, 'call', call)
    for i in (0, 1):
        job = tmp_path / str(i)
        job.mkdir()
        apk_session.execute(args, job)
        assert json.loads((job/'timings.json').read_text())['reused_session'] == bool(i)
    apk_file.write_bytes(b'other')
    with pytest.raises(ValueError, match='pinned'):
        apk_session.execute(args, tmp_path)
    args.close_session = True
    apk_session.execute(args)
    assert calls == ['new', 'upload', 'exec', 'download', 'download', 'upload', 'exec', 'download', 'stop']
    args.session = '../bad'
    with pytest.raises(ValueError, match='name'):
        apk_session.execute(args)
