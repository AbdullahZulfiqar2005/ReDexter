import pytest
from benchmarks.phase17.score import summarize
from benchmarks.phase17.trial import target


def test_target(tmp_path):
    root = tmp_path/'smali/org/example'
    root.mkdir(parents=True)
    (root/'Z.smali').write_bytes(b'    const-string v0, "Last choice"\n')
    (root/'A.smali').write_bytes(b'    const-string v0, "Repeated text"\n'*2 +
                                 b'    const-string/jumbo p2, "First choice"\n')
    assert target(tmp_path, 'org.example') == ('smali/org/example/A.smali', b'First choice')
    assert target(tmp_path, 'org.other') is None


def test_denominator_and_audit():
    ok = dict(signed_payload=True, strict=True)
    checked = dict(exact=True, direct=ok, noop=ok, request=dict(ok, target=True, exported=True),
                   wrong=dict(ok, target=False, exported=True))
    row = dict(exact=True, reparsed=True, target_found=True)
    for case in ('direct','noop','request','wrong'):
        row[case] = dict(checked[case], assembled=True, mismatches=0)
    report = dict(runtime='untested', rows=[row, {}, {}, {}, {}])
    audit = {'0':checked}
    scores = summarize(report, audit)
    assert scores['enrolled'] == 5
    assert scores['counts']['all_controls_and_request_strict'] == 1
    assert scores['counts']['negative_control'] == 1
    assert summarize(report, {})['counts']['all_controls_and_request_strict'] == 0
    row['request']['target'] = False
    with pytest.raises(ValueError, match='disagrees'):
        summarize(report, audit)


def test_noop_outputs_separate(tmp_path, monkeypatch):
    from benchmarks.phase17 import trial
    src = tmp_path/'input'
    folder = src/'smali'
    folder.mkdir(parents=True)
    (folder/'A.smali').write_bytes(b'.class LA;\n.super Ljava/lang/Object;\n')
    built = []

    def fake_build(tools, apk, meta, source, work, row, expected):
        work.mkdir()
        built.append(source)
        assert (source/'smali/A.smali').is_file()

    monkeypatch.setattr(trial, 'rebuild', fake_build)
    row = {}
    trial.evaluate(tmp_path, None, (None, None, src, None), row, False)
    assert row['exact'] and row['reparsed']
    assert built == [src, tmp_path/'noop-export']
    assert row['request']['blocked'] == 'no_target'
