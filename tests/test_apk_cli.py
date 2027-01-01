"""Exercise APK transport and Smali stages without a local Android toolchain."""
import json
from pathlib import Path
import shutil
import zipfile

import pytest

from redexter import apk, apk_worker
from redexter.cli import main
from redexter.rsmali.tree import Tree, create_tree


@pytest.fixture
def source(tmp_path):
    src = tmp_path / "decoded/smali"
    src.mkdir(parents=True)
    shutil.copyfile(Path(__file__).parents[1] / "benchmarks/phase3/Label.smali", src / "Label.smali")
    create_tree(src.parent, tmp_path / "project")
    return Tree(tmp_path / "project")


def test_round_trip(source, tmp_path):
    assert apk_worker.export(source, tmp_path, False) == 0
    assert not (tmp_path / "changes.diff").read_bytes()
    assert (tmp_path / "export/smali/Label.smali").read_bytes() == source.original("smali/Label.smali")


def test_replace_and_plan(source, tmp_path):
    apk_worker.edit(source, {"replace": ["Ready", "Let's go"]}, tmp_path)
    assert apk_worker.export(source, tmp_path, True) == 1
    data = source.original("smali/Label.smali")
    assert (tmp_path / "export/smali/Label.smali").read_bytes() == data.replace(b"Ready", b"Let's go")
    assert "Let's go" in (tmp_path / "changes.diff").read_text()
    plan = json.loads((tmp_path / "plan.json").read_text())
    plan["edits"][0]["source_sha256"] = "a"*64
    (tmp_path / "plan.json").write_text(json.dumps(plan))
    with pytest.raises(ValueError, match="stale"):
        apk_worker.edit(source, {"plan": True}, tmp_path)


def test_project(source, tmp_path):
    shutil.copytree(source.root / "view", tmp_path / "views")
    shutil.copyfile(source.root / "project.json", tmp_path / "project.json")
    view = tmp_path / "views/smali/Label.rsm"
    view.write_bytes(view.read_bytes().replace(b"Ready", b"New"))
    apk_worker.edit(source, {"project": True}, tmp_path)
    assert apk_worker.export(source, tmp_path, True) == 1
    (tmp_path / "project.json").write_text("{}")
    with pytest.raises(ValueError, match="does not match"):
        apk_worker.edit(source, {"project": True}, tmp_path)


def test_no_guess_on_duplicate(source, tmp_path):
    src = source.root / "original/smali"
    text = (src / "Label.smali").read_text()
    (src / "Second.smali").write_text(text.replace("Lsample/Label;", "Lsample/Second;"))
    with pytest.raises(ValueError, match="2 matching"):
        apk_worker.edit(source, {"replace": ["Ready", "changed"]}, tmp_path)


def test_cli_transport(tmp_path, monkeypatch):
    original = tmp_path / "My App.APK"
    with zipfile.ZipFile(original, "w") as z:
        z.writestr("AndroidManifest.xml", b"test")
        z.writestr("classes.dex", b"original")
    out = tmp_path / "out"
    monkeypatch.setattr(apk.shutil, "which", lambda _: "colab")
    def worker(tmp, session):
        assert session.startswith("redexter-")
        with zipfile.ZipFile(tmp / "input.zip") as z:
            assert z.read("input.apk") == original.read_bytes()
            assert "redexter/apk_worker.py" in z.namelist()
            assert not any("runs/" in n for n in z.namelist())
        result = tmp / "result.zip"
        with zipfile.ZipFile(result, "w") as z:
            z.writestr("rebuilt.apk", original.read_bytes())
            z.writestr("report.json", json.dumps(dict(package="test", classes=2, token_edits=0,
                        input_sha256=apk.digest(original), apk_sha256=apk.digest(original), strict="passed")))
        return result
    monkeypatch.setattr(apk, "remote", worker)
    args = [str(original), "--colab", "--out", str(out)]
    assert main(args) == 0
    assert (out / "rebuilt.apk").read_bytes() == original.read_bytes()
    assert main(args) == 2


def test_failed_job_releases_vm(tmp_path, monkeypatch):
    calls = []
    def fail(cmd, **kwargs):
        calls.append(cmd[1])
        if cmd[1] == "upload":
            raise OSError("transfer failed")
        return apk.subprocess.CompletedProcess(cmd, 0)
    monkeypatch.setattr(apk.subprocess, "run", fail)
    with pytest.raises(OSError):
        apk.remote(tmp_path, "test")
    assert calls == ["new", "upload", "stop"]


def test_recover_verified_result_offline(tmp_path, monkeypatch, capsys):
    original = tmp_path / "home services.apk"
    out = tmp_path / "destination"
    with zipfile.ZipFile(original, "w") as z:
        z.writestr("AndroidManifest.xml", b"manifest")
        z.writestr("classes.dex", b"sample")

    def worker(tmp, session):
        path = tmp / "result.zip"
        with zipfile.ZipFile(path, "w") as z:
            z.writestr("report.json", json.dumps(dict(package="demo", classes=1, token_edits=0,
                       input_sha256=apk.digest(original), apk_sha256=apk.digest(original), strict="passed")))
            z.write(original, "rebuilt.apk")
        return path

    monkeypatch.setattr(apk, "remote", worker)
    monkeypatch.setattr(apk.shutil, "which", lambda _: "colab")
    with monkeypatch.context() as patch:
        patch.setattr(apk.shutil, "disk_usage", lambda _: shutil._ntuple_diskusage(1, 1, 0))
        assert main([str(original), "--out", str(out), "--colab"]) == 2
    assert not out.exists()
    saved, = tmp_path.glob(".redexter-result-*/result.zip")
    assert "--resume" in capsys.readouterr().err
    monkeypatch.setattr(apk, "remote", lambda *a: pytest.fail("unexpected upload"))
    monkeypatch.setattr(apk.shutil, "which", lambda _: None)
    args = [str(original), "--resume", str(saved), "--out", str(out)]
    data = original.read_bytes()
    original.write_bytes(data + b"changed")
    assert main(args) == 2
    assert saved.exists() and not out.exists()
    original.write_bytes(data)
    assert main(args) == 0
    assert saved.exists() and (out / "rebuilt.apk").read_bytes() == data


def test_untrusted_result_blocked_before_writing(tmp_path):
    archive = tmp_path / "result.zip"
    out = tmp_path / "out"
    with zipfile.ZipFile(archive, "w") as z:
        z.writestr("report.json", '{"input_sha256":"demo"}')
        z.writestr("../outside", b"unsafe")
    with pytest.raises(ValueError, match="unsupported ZIP"):
        apk.extract_result(archive, out, "demo", 8)
    assert not out.exists() and not (tmp_path / "outside").exists()


def test_download_failure_preserves_remote(tmp_path, monkeypatch, capsys):
    calls = []
    def transfer(cmd, **kwargs):
        calls.append(cmd[1])
        if cmd[1] == "download":
            if cmd[-2].endswith("state.json"):
                Path(cmd[-1]).write_text('{"stage":"finished","sha256":"expected"}')
            else:
                raise OSError("interrupted")
        return apk.subprocess.CompletedProcess(cmd, 0)
    monkeypatch.setattr(apk.subprocess, "run", transfer)
    with pytest.raises(OSError):
        apk.remote(tmp_path, "trial")
    assert calls.count("download") == 4 and "stop" not in calls
    assert "colab download -s trial" in capsys.readouterr().err
