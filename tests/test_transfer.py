"""Offline checks. No Android tools, downloads or language models."""
import base64
import hashlib
import io
import json
from pathlib import Path
import re
import zipfile

import pytest

from scripts import colab_pilot as pilot, prepare_colab
from scripts.diagnostic_overlap import overlap


def manifest():
    return json.loads(pilot.MANIFEST.read_text())


def test_frozen_inputs():
    dev = json.loads((pilot.ROOT / "manifests/development_25.json").read_text())
    data = manifest()
    pilot.validate(data, dev)
    for lo, hi in ((0, 2), (2, 8), (8, 30)):
        assert sum(lo * 2**20 <= a["bytes"] < hi * 2**20 for a in data["apps"]) == 2
    data["apps"][0]["package"] = "org.billthefarmer.newapp"
    with pytest.raises(ValueError):
        pilot.validate(data, dev)
    data = manifest()
    data["apps"][0]["sha256"] = dev[0]["sha256"]
    with pytest.raises(ValueError):
        pilot.validate(data, dev)


def test_hash_before_build(tmp_path, monkeypatch):
    monkeypatch.setattr(pilot.setup, "CACHE", tmp_path)
    urls = []
    def fake(url, dest):
        urls.append(url)
        dest.write_bytes(b"wrong input")
    monkeypatch.setattr(pilot.setup, "download", fake)
    with pytest.raises(ValueError, match="SHA-256"):
        pilot.fetch(manifest()["apps"][0])
    assert len(urls) == 2


def test_pilot_resume_and_overlap(tmp_path, monkeypatch):
    data = manifest()
    first = data["apps"][0]
    missing = data["apps"][-1]
    calls = []
    def fetch(app):
        if app == missing:
            raise ValueError("Missing from archive")
        return app

    def fake_build(app):
        calls.append(app)
        job = tmp_path / app["sha256"] / "attempt-demo"
        job.mkdir(parents=True)
        ok = app == first
        report = dict(sha256=app["sha256"], package=app["package"], job=str(job),
                      clean_source_build=ok, implementation="v4", backend="none", calls=0,
                      status="rebuilt" if ok else "java_blocked")
        if ok:
            report["identity"] = {"package": app["package"]}
            for name, key in (("rebuilt.apk", "apk_sha256"), ("source.zip", "source_sha256")):
                (job / name).write_bytes(b"demo")
                report[key] = hashlib.sha256(b"demo").hexdigest()
            (job / "clean-build.log").touch()
        else:
            (job / "deterministic.json").write_text(json.dumps(dict(log="compile-1.log", groups={"x": 2})))
            (job / "compile-1.log").write_text("File.java:3: error: illegal start of expression\n?? a;\n" * 2)
        (job / "report.json").write_text(json.dumps(report))
        return report

    monkeypatch.setattr(pilot, "fetch", fetch)
    def run(code="v4"):
        return pilot.run_pilot(tmp_path, data, {"code": code}, fake_build)

    result = run()
    assert (result["completed"], result["enrolled"], result["rebuilt"]) == (5, 6, 1)
    assert result["apps"][-1]["status"] == "download_failed"
    assert len(calls) == 5
    monkeypatch.setattr(pilot, "fetch", lambda app: app)
    result = run()
    assert len(calls) == result["completed"] == 6
    pilot.export_reports(tmp_path, result)
    with zipfile.ZipFile(tmp_path / "reports.zip") as z:
        stats = json.loads(z.read("overlap.json"))
        assert stats == overlap(tmp_path)
        assert len(stats["diagnostics"][0]["namespaces"]) == 5
        assert sum(stats["placeholder_lines_by_app"].values()) == 5
        assert all(not name.endswith(".apk") for name in z.namelist())
    with pytest.raises(ValueError, match="Experiment changed"):
        run("v5")
    (Path(result["apps"][0]["job"]) / "source.zip").write_bytes(b"changed")
    with pytest.raises(ValueError, match="artifact mismatch"):
        run()


def test_notebook(tmp_path, monkeypatch):
    monkeypatch.setattr(prepare_colab, "ROOT", tmp_path)
    (tmp_path / "runs").mkdir()
    receipt = tmp_path / "receipt"
    receipt.write_text("test only")
    prepare_colab.write_pilot([], receipt)
    doc = json.loads((tmp_path / "runs/redexter-pilot.ipynb").read_text())
    code = "".join(doc["cells"][-1]["source"])
    compile(code, "pilot", "exec")
    payload = re.search(r'b64decode\("([^"]+)"', code)[1]
    with zipfile.ZipFile(io.BytesIO(base64.b64decode(payload))) as z:
        assert z.read("runs/colab-input/licenses/android-sdk-license") == b"test only"


def test_multiple_unknown_types_in_same_block(tmp_path):
    from redexter.analysis.javac_parser import JavacDiagnostic
    from redexter.stages.recovery import declaration_edits

    f = tmp_path / "app/src/main/java/Demo.java"
    f.parent.mkdir(parents=True)
    source = """class Demo {
    String label = "??";
    void f(boolean flag) {
        ?? count;
        ?? ready;
        ?? ambiguous;
        ?? accumulator;
        if (flag) count = 2; else count = 9;
        ready = count > 1;
        if (flag) ambiguous = 1; else ambiguous = null;
        accumulator += 1;
    }
}"""
    f.write_text(source)
    errors = [JavacDiagnostic(str(f), line, "error", "illegal start of expression")
              for line in (4, 4, 5, 6, 7)]
    assert list(declaration_edits(tmp_path, errors, "")) == [
        (f, source.replace("?? count;", "int count;").replace("?? ready;", "boolean ready;"))]
    assert f.read_text() == source
    f.write_text(source.replace("ready = count > 1;", "ready = ;"))
    assert not list(declaration_edits(tmp_path, errors, ""))
