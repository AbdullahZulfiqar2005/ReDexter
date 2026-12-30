"""One authorized APK per run. Only a clean build of the exported source counts."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
import xml.etree.ElementTree as ET
import time
import traceback
import zipfile
from collections import Counter
from dataclasses import asdict
from pathlib import Path

from redexter.analysis.failures import classify
from redexter.analysis.javac_parser import parse_javac_output
from redexter.config import DEFAULT_ROOT, Toolchain
from redexter.pipeline import APK_PATH, write_json
from redexter.repair.antigravity import AntigravityChat
from redexter.repair.agent import run_multi_tool_agent, _progress
from redexter.stages.builder import run_gradle_task
from redexter.stages.extract import compute_sha256, extract_apk
from redexter.stages.recovery import candidate_imports, diagnostic_edits, declaration_edits
from redexter.stages.bytecode_recovery import bytecode_edits
from redexter.stages.library_recovery import library_edits, synthetic_helpers, enum_subclasses
from redexter.stages.redecompile import alternate_sources, alternate_edits
from redexter.repair.loop import _count_syntax_errors
from redexter.stages.stabilizer import build_stabilized, stabilize_project

JAVA = ":app:compileDebugJavaWithJavac"


def fingerprint():
    digest = hashlib.sha256()
    for f in sorted((DEFAULT_ROOT / "redexter").rglob("*.py")) + [
        DEFAULT_ROOT / "notebooks/worker.py", DEFAULT_ROOT / "scripts/colab_rebuild.py",
        DEFAULT_ROOT / "scripts/agent_reply.py", DEFAULT_ROOT / "scripts/colab_batch.py",
        DEFAULT_ROOT / "fixtures/Counter/gradle/wrapper/gradle-wrapper.properties",
    ]:
        digest.update(str(f.relative_to(DEFAULT_ROOT)).encode())
        digest.update(f.read_bytes())
    return digest.hexdigest()


def profile(apk, raw):
    with zipfile.ZipFile(apk) as archive:
        names = archive.namelist()
        executables = [n for n in names if re.fullmatch(r"classes\d*\.dex", n)]
        if not executables or "AndroidManifest.xml" not in names:
            raise ValueError("Expected a standalone APK containing DEX and AndroidManifest.xml")
        native = [n for n in names if n.startswith("lib/") and n.endswith(".so")]
    java = raw / "app/src/main/java"
    files = list(java.rglob("*.java"))
    if not files:
        raise ValueError("JADX export contains no Java sources")
    manifest = ET.parse(raw / "app/src/main/AndroidManifest.xml").getroot()
    android = "{http://schemas.android.com/apk/res/android}"
    components = {kind: [node.get(android + "name") for node in manifest.findall("application/" + kind)]
                  for kind in ("activity", "activity-alias", "service", "provider", "receiver")}
    return dict(components=components, size=apk.stat().st_size, dex=len(executables), native_libraries=native,
                resources=sum(n.startswith("res/") for n in names),
                java_files=len(files), short_class_names=sum(len(f.stem) <= 2 for f in files),
                kotlin_markers=(java / "kotlin").is_dir() or any(n.endswith(".kotlin_module") for n in names))


def export_source(project, dest):
    """Only copy project inputs. Never reuse build directories or local.properties."""
    dest.mkdir()
    for rel in ("gradlew", "gradlew.bat", "gradle/wrapper", "settings.gradle", "gradle.properties",
                "build.gradle", "app/build.gradle", "app/src/main"):
        src = project / rel
        if not src.exists() and rel == "gradlew.bat":
            continue
        target = dest / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        if src.is_dir():
            shutil.copytree(src, target, symlinks=True)
        else:
            shutil.copy2(src, target, follow_symlinks=False)
    for f in dest.rglob("*"):
        if f.is_symlink() or f.suffix.lower() in {".dex", ".apk", ".class", ".smali"}:
            raise ValueError(f"Unexpected binary or link in source export: {f.relative_to(dest)}")
    java = dest / "app/src/main/java"
    if not any(java.rglob("*.java")):
        raise ValueError("No remaining Java sources")


def check_package(tc, apk, original, expected):
    """Check identity and launcher preservation without installing either package."""
    aapt = Path(tc.android_sdk) / "build-tools/35.0.0/aapt2"
    def inspect(path):
        result = subprocess.run([str(aapt), "dump", "badging", str(path)], capture_output=True,
                                timeout=60, text=True, errors="replace", check=True)
        package = re.search(r"^package: name='([^']+)'", result.stdout, re.M)
        launcher = re.search(r"^launchable-activity: name='([^']+)'", result.stdout, re.M)
        return package[1] if package else None, launcher[1] if launcher else None
    before = inspect(original)
    after = inspect(apk)
    if before[0] != expected or after != before:
        raise ValueError(f"Package/launcher mismatch: {before} -> {after}, expected {expected}")
    return {"package": after[0], "launcher": after[1]}


def verify_artifact(apk, original):
    with zipfile.ZipFile(apk) as z:
        names = set(z.namelist())
        if not {"AndroidManifest.xml", "classes.dex", "resources.arsc"} <= names or z.testzip():
            raise ValueError("Incomplete or corrupt assembled APK")
        if not z.read("classes.dex").startswith(b"dex\n"):
            raise ValueError("Invalid DEX header")
        with zipfile.ZipFile(original) as old:
            if set(n for n in old.namelist() if n.startswith("lib/") and n.endswith(".so")) - names:
                raise ValueError("Missing original native libraries")
    if compute_sha256(apk) == compute_sha256(original):
        raise ValueError("Identical input APK supplied as output")


class GPUChat:
    """Load the local Colab worker lazily, preserving the pinned model and GPU-only policy."""
    def __init__(self, output):
        self.output = output
        self.worker = None

    def __call__(self, messages):
        if self.worker is None:
            import importlib.util
            spec = importlib.util.spec_from_file_location("worker", DEFAULT_ROOT / "notebooks/worker.py")
            self.worker = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(self.worker)
            write_json(self.output / "model.json", self.worker.metadata)
        return self.worker.chat_infer({"messages": messages})


def recover_imports(project, package, initial, compile_fn, actions, propose=candidate_imports):
    current = initial
    for _ in range(3):
        errors = parse_javac_output(current.combined_output)
        if current.ok or not errors or current.exit_code == 124:
            break
        proposals = list(propose(project, errors, package))
        if not proposals:
            break
        saved = {f: f.read_bytes() if f.exists() else None for f, _ in proposals}
        accepted = False
        try:
            for f, text in proposals:
                f.parent.mkdir(parents=True, exist_ok=True)
                f.write_text(text)
            trial = compile_fn(project)
            after = parse_javac_output(trial.combined_output)
            if trial.ok or (trial.exit_code != 124 and after and _progress(errors, after)):
                current = trial
                accepted = True
        finally:
            if not accepted:
                for path, data in saved.items():
                    if data is None:
                        path.unlink(missing_ok=True)
                    else:
                        path.write_bytes(data)
        actions.append(dict(rule=propose.__name__, files=[str(f.relative_to(project)) for f in saved],
                            accepted=accepted))
        if not accepted:
            break
    return current


def rebuild(apk, output, tc, *, chat=None, steps=120, seconds=3600, backend="qwen", resources_only=False):
    if backend not in ("qwen", "antigravity"):
        raise ValueError("Unknown repair backend")
    apk, output = Path(apk).resolve(), Path(output).resolve()
    digest = compute_sha256(apk)
    base = output / digest
    base.mkdir(parents=True, exist_ok=True)
    job = Path(tempfile.mkdtemp(prefix="attempt-", dir=base))
    print(f"ReDexter run: {job}", flush=True)
    started = time.monotonic()
    report = dict(input=apk.name, sha256=digest, implementation=fingerprint(), versions=tc.versions,
                  job=str(job), stage="extract", status="running", builds=[], actions=[],
                  assembled=False, clean_source_build=False, behavior="not_measured",
                  backend=backend if steps and not resources_only else "none", resources_passed=False,
                  max_steps=steps, repair_seconds=seconds, calls=0, replayed=0)

    def save(stage):
        report.update(stage=stage, elapsed_seconds=round(time.monotonic() - started, 2))
        write_json(job / "report.json", report)
        print(f"[{report['elapsed_seconds']}s] {stage}", flush=True)

    def record(build):
        evidence = classify(build)
        if build.log_path:
            evidence["log"] = str(build.log_path.relative_to(job))
        report["builds"].append(evidence)
        save(build.task + " " + evidence["kind"])
        return build

    def compile_fn(folder):
        return record(run_gradle_task(folder, JAVA, tc, job / f"compile-{len(report['builds'])}.log"))

    try:
        save("extract")
        ex = extract_apk(apk, job, tc, attempt_raw_build=False)
        report["profile"] = profile(apk, ex.raw_dir)
        save("stabilize")
        project = job / "working"
        rep = stabilize_project(ex.raw_dir, ex.decoded_dir, apk, project, tc,
                                tc.workspace_root / "fixtures/Counter", run_builds=False)
        report.update(package=rep.app_package, actions=rep.actions,
                      sdk=[rep.min_sdk, rep.target_sdk, rep.compile_sdk],
                      dependencies=asdict(rep.prune_report))
        save("resources")
        build_stabilized(rep, tc, resources_only=True)
        if not record(rep.resource_build).ok:
            report["status"] = "resources_blocked"
            return report
        report["resources_passed"] = True
        if resources_only:
            report["status"] = "resources_passed"
            return report
        save("deterministic")
        current = compile_fn(project)
        current = recover_imports(project, ex.decoded_dir, current, compile_fn, rep.actions, enum_subclasses)
        current = recover_imports(project, rep.app_package, current, compile_fn, rep.actions, declaration_edits)
        if (tc.jadx_bin and not current.ok and current.exit_code != 124
                and _count_syntax_errors(parse_javac_output(current.combined_output))):
            save("alternate_jadx")
            alternate = alternate_sources(apk, tc, job, rep.actions)
            if alternate:
                current = recover_imports(project, alternate, current, compile_fn, rep.actions, alternate_edits)
        # Revisit library diagnostics when fixing parse errors reveals new types.
        for rule, context in ((library_edits, ex.raw_dir), (synthetic_helpers, ex.raw_dir),
                              (declaration_edits, rep.app_package),
                              (candidate_imports, rep.app_package), (diagnostic_edits, rep.app_package),
                              (bytecode_edits, ex.decoded_dir), (library_edits, ex.raw_dir)):
            current = recover_imports(project, context, current, compile_fn, rep.actions, rule)
        write_json(job / "deterministic.json", classify(current))
        if not current.ok:
            if current.exit_code == 124 or not parse_javac_output(current.combined_output) or not steps:
                report["status"] = classify(current)["kind"] + "_blocked"
                return report
            save("model_repair")
            deadline = time.monotonic() + seconds
            provider = chat or (AntigravityChat(output, job, deadline) if backend == "antigravity" else GPUChat(job))
            model = [os.getenv("REDEXTER_MODEL", "default"), os.getenv("REDEXTER_REVISION", "default")]
            cache = base / "responses"
            if backend == "qwen":
                cache.mkdir(exist_ok=True)
            def infer(messages):
                if time.monotonic() >= deadline:
                    return {"error": "time_budget"}
                key = hashlib.sha256(json.dumps([digest, report["implementation"], tc.versions,
                                                 model, steps, seconds, messages], sort_keys=True).encode()).hexdigest()
                path = cache / (key + ".json")
                if backend == "qwen" and path.exists():
                    answer = json.loads(path.read_text())
                    report["replayed"] += 1
                else:
                    answer = provider(messages)
                    report["calls"] += 1
                    if backend == "qwen" and not answer.get("error"):
                        write_json(path, answer)
                with (job / "journal.jsonl").open("a") as stream:
                    stream.write(json.dumps(dict(request=key, response=answer)) + "\n")
                return answer

            first = [current]
            agent = run_multi_tool_agent(project_dir=project, decoded_dir=ex.decoded_dir,
                    run_id="repair", toolchain=tc, chat_fn=infer, max_steps=steps,
                    compile_fn=lambda d: first.pop() if first else compile_fn(d),
                    assemble_on_clean=False, artifacts_dir=job, measure_tokens=backend == "qwen")
            report["agent"] = {k: v for k, v in asdict(agent).items() if k != "steps"}
            report["agent"]["tool_counts"] = dict(Counter(step.tool for step in agent.steps))
            if not agent.clean_build:
                report["status"] = agent.stop_reason
                return report
        save("export")
        export = job / "source"
        export_source(project, export)
        report["remaining_decompiler_stubs"] = sum(
            f.read_text(errors="replace").count("Method not decompiled:")
            for f in (export / "app/src/main/java").rglob("*.java"))
        report["review_required"] = bool(report["remaining_decompiler_stubs"] or
                                         report.get("agent", {}).get("removed_calls"))
        archive = Path(shutil.make_archive(str(job / "source"), "zip", export))
        report["source_sha256"] = compute_sha256(archive)
        save("clean_assembly")
        # Rebuild from the actual deliverable, in a fresh location.
        with tempfile.TemporaryDirectory(dir=job) as temp:
            clean = Path(temp)
            shutil.unpack_archive(archive, clean)
            build = record(run_gradle_task(clean, ":app:assembleDebug", tc, job / "clean-build.log", timeout=900))
            if not build.ok:
                report["status"] = "clean_assembly_failed"
                return report
            verify_artifact(clean / APK_PATH, apk)
            if tc.android_sdk:
                report["identity"] = check_package(tc, clean / APK_PATH, apk, rep.app_package)
            target = job / "rebuilt.apk"
            shutil.copyfile(clean / APK_PATH, target)
            report.update(assembled=True, clean_source_build=True, status="rebuilt",
                          apk_sha256=compute_sha256(target))
    except Exception as exc:
        report.update(status="error", error=f"{type(exc).__name__}: {exc}")
        (job / "exception.log").write_text(traceback.format_exc())
    finally:
        save(report["stage"])
        write_json(base / "latest.json", report)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("apk", type=Path)
    parser.add_argument("--out", type=Path, default=Path("runs/colab-rebuild"))
    parser.add_argument("--steps", type=int, default=120)
    parser.add_argument("--seconds", type=int, default=3600)
    parser.add_argument("--backend", choices=["qwen", "antigravity"], default="qwen")
    parser.add_argument("--resources-only", action="store_true")
    args = parser.parse_args()
    if args.steps < 0 or args.seconds <= 0:
        parser.error("steps must be nonnegative and seconds positive")
    result = rebuild(args.apk, args.out, Toolchain.discover(), steps=args.steps, seconds=args.seconds,
                     backend=args.backend, resources_only=args.resources_only)
    print(json.dumps({k: result.get(k) for k in ("input", "job", "status", "error", "clean_source_build",
                                                 "behavior", "calls", "replayed")}), flush=True)
    return 0 if result["resources_passed" if args.resources_only else "clean_source_build"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
