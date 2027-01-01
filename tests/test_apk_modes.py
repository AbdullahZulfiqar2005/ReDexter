"""Exercise worker mode boundaries using a Python stand-in for the hosted Android tools."""
import json
from pathlib import Path
from zipfile import ZipFile

import pytest

from benchmarks.colab.inputs import digest, partition
from redexter import apk, apk_worker
from redexter.cli import main


@pytest.fixture
def app(tmp_path, monkeypatch):
    original = tmp_path / 'demo.apk'
    with ZipFile(original, "w") as z:
        z.writestr("AndroidManifest.xml", b"app")
        for i, dex in enumerate(["classes.dex", "classes2.dex", "classes3.dex"]):
            z.writestr(dex, f"dex{i}".encode())
    label = (Path(__file__).parents[1] / "benchmarks/phase3/Label.smali").read_bytes()
    calls = []

    class Fake:
        def __init__(self, job):
            self.job = job

        def run(self, *args):
            return "package: name='test'"

        def prepare(self):
            calls.append("key")
            return {}

        def inspect(self, path, app):
            from benchmarks.colab.inputs import inspect_zip
            return {"dex": inspect_zip(path)[0]}

        def decode(self, path, meta, dest):
            calls.append(("decode", sorted(meta["dex"])))
            for name in meta["dex"]:
                folder = dest / partition(name)
                folder.mkdir(parents=True)
                for cls in ("Label", "Extra"):
                    raw = label.replace(b"Lsample/Label;", f"Lsample/{cls};".encode())
                    if path.name == "rebuilt.apk":
                        raw = (self.job / "expected" / partition(name) / (cls + ".smali")).read_bytes()
                    (folder / (cls + ".smali")).write_bytes(raw)

        def assemble(self, src, meta, work):
            import shutil
            calls.append(("assemble", sorted(meta["dex"])))
            paths = {}
            for name in meta["dex"]:
                shutil.copytree(src / partition(name), self.job / "expected" / partition(name))
                paths[name] = work / name
                paths[name].write_bytes(b"assembled")
            return paths

        def package(self, path, meta, paths, work, stage):
            calls.append("sign")
            final = work / "test.apk"
            final.write_bytes(b"signed")
            return final, {"apk_sha256": digest(final), "dex": {n: digest(p) for n,p in paths.items()}}

    def worker(client, session):
        folder = tmp_path / session
        with ZipFile(client / "input.zip") as bundle:
            bundle.extractall(folder)
        out = folder / "output"
        out.mkdir()
        apk_worker.build(folder, out, json.loads((folder / "options.json").read_text()), lambda _: None)
        with ZipFile(client / "result.zip", "w") as z:
            for p in out.rglob("*"):
                z.write(p, p.relative_to(out))
        return client / "result.zip"

    monkeypatch.setattr(apk_worker, "Android", Fake)
    monkeypatch.setattr(apk_worker, "bootstrap", lambda: None)
    monkeypatch.setattr(apk, "remote", worker)
    monkeypatch.setattr(apk.shutil, "which", lambda _: "colab")
    return original, calls


def test_modes(app, tmp_path):
    original, calls = app
    args = [str(original), "--colab", "--out"]
    inspect = tmp_path / "inspect"
    assert main(args + [str(inspect), "--decompile", "--dex", "classes2.dex"]) == 0
    assert calls == [("decode", ["classes2.dex"])]
    assert not (inspect / "rebuilt.apk").exists() and not (inspect / "export").exists()
    assert "Signed with" not in (inspect / "index.html").read_text()
    project = inspect / "project"
    view = project / "view/smali_classes2/Label.rsm"
    inc = tmp_path / "inc"
    build = args + [str(inc), "--incremental", "--project", str(project)]
    assert main(build) == 2
    view.write_bytes(view.read_bytes().replace(b"Ready", b"Changed"))
    calls.clear()
    assert main(build) == 0
    assert calls == ["key", ("decode", ["classes2.dex"]), ("assemble", ["classes2.dex"]),
                     "sign", ("decode", ["classes2.dex"])]
    report = json.loads((inc / "report.json").read_text())
    assert report["classes"] == 1 and report["token_edits"] == 1
    assert sorted(report["reused_dex"]) == ["classes.dex", "classes3.dex"]
    assert b"Changed" in (inc / "export/smali_classes2/Label.smali").read_bytes()
    assert main(args + [str(tmp_path / "full")]) == 0
    assert ("assemble", ["classes.dex", "classes2.dex", "classes3.dex"]) in calls


@pytest.mark.parametrize("args", [["--incremental"], ["--decompile","--replace","x","y"],
                                  ["--dex","classes.dex"], ["--decompile","--dex","classes4.dex"]])
def test_invalid_combinations(app, tmp_path, args):
    original, calls = app
    assert main([str(original), "--colab", "--out", str(tmp_path / "out"), *args]) == 2
    assert not calls


def test_stale_or_outside_target(tmp_path):
    with pytest.raises(ValueError):
        apk_worker.selected_inputs(tmp_path, {"changes":{"smali/../example.rsm":"a"}}, {"classes.dex":"a"})
    with pytest.raises(ValueError):
        apk_worker.selected_inputs(tmp_path, {"changes":{"smali_classes3/Test.rsm":"a"}}, {"classes.dex":"a"})


def test_worker_launch_timeout_recovers_existing_result(tmp_path, monkeypatch):
    archive = tmp_path / "expected.zip"
    archive.write_bytes(b"worker result")
    state = json.dumps({"stage": "finished", "sha256": digest(archive)})
    actions = []
    def command(cmd, **kwargs):
        actions.append(cmd[1])
        if cmd[1] == "exec":
            raise apk.subprocess.TimeoutExpired(cmd, 150)
        if cmd[1] == "download":
            if cmd[-2].endswith("state.json"):
                Path(cmd[-1]).write_text(state)
            else:
                Path(cmd[-1]).write_bytes(archive.read_bytes())
        return apk.subprocess.CompletedProcess(cmd, 0)
    monkeypatch.setattr(apk.subprocess, "run", command)
    assert apk.remote(tmp_path, "test").read_bytes() == archive.read_bytes()
    assert actions.count("exec") == 1 and actions[-1] == "stop"


def test_multiple_plan_partitions(tmp_path):
    plan = {"schema": 1, "edits": [
        dict(file=f"{prefix}/Label.smali", source_sha256="a"*64, method="example",
             line=1, before="old", after="new")
        for prefix in ("smali", "smali_classes3")
    ]}
    (tmp_path / "plan.json").write_text(json.dumps(plan))
    selected, targets = apk_worker.selected_inputs(tmp_path, {"plan":True},
                                                  ["classes.dex", "classes2.dex", "classes3.dex"])
    assert selected == ["classes.dex", "classes3.dex"]
    assert len(targets) == 2


def test_unsupported_edit_stops_before_colab(app, tmp_path):
    original, calls = app
    inspect = tmp_path / "project-run"
    assert main([str(original), "--decompile", "--colab", "--out", str(inspect)]) == 0
    calls.clear()
    project = inspect / "project"
    path = project / "view/smali/Label.rsm"
    path.write_bytes(b"invalid view")
    assert main([str(original), "--incremental", "--colab", "--project", str(project),
                 "--out", str(tmp_path / "edited")]) == 2
    assert calls == []
