"""Assisted APK reconstruction demo for the pinned Expression Evaluator release."""
import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

from redexter.analysis.java_parser import parse_java_file
from redexter.analysis.smali_aligner import SmaliIndex
from redexter.config import Toolchain
from redexter.repair.loop import apply_method_replacement
from redexter.repair.validator import validate_candidate_patch
from redexter.stages.builder import run_gradle_task
from redexter.stages.extract import compute_sha256, extract_apk
from redexter.stages.stabilizer import stabilize_project

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
APK_HASH = "f6bb213002a5fa0d917fa4058f7ea9086399ac0ac2f5d91b2488294e7fbc8d73"
MODEL_HASH = "cc324af070c2ecbfd324a30884d2f951a7ff756aba85cb811a6ec436933bb046"


def replace_once(text, old, new):
    if text.count(old) != 1:
        raise ValueError(f"Unexpected JADX output for {old!r}")
    return text.replace(old, new)


def reviewed_fix(name, source, smali):
    # JADX merged the saved start index and the advancing cursor.
    if name == "GrabIdentifier":
        if "move v7, v3" not in smali or "{p1, v7, v3}" not in smali:
            raise ValueError("Missing original substring range")
        source = replace_once(source, "int i = CountWhiteSpaces(st);",
                              "int i = CountWhiteSpaces(st);\n            int start = i;")
        source = replace_once(source, "i != i", "start != i")
        return replace_once(source, "substring(i, i)", "substring(start, i)")
    # The DEX converts both operands before division.
    if "div-double" not in smali or "long-to-double" not in smali:
        raise ValueError("Missing original double division")
    return replace_once(source, "fraction.longValue() / decimal.longValue()",
                        "fraction.doubleValue() / decimal.doubleValue()")


def check_logic(folder, tree, work):
    work.mkdir()
    (work / tree.name).write_bytes(tree.read_bytes())
    result = subprocess.run(["javac", "-d", str(work), str(work / tree.name),
                             str(folder / "tSyntaxNode.java"), str(HERE / "Check.java")],
                            text=True, capture_output=True, timeout=45)
    if result.returncode == 0:
        result = subprocess.run(["java", "-cp", str(work), "dudeofx.eval.Check"],
                                text=True, capture_output=True, timeout=15)
    (work / "test.log").write_text(result.stdout + result.stderr)
    print(result.stdout + result.stderr, flush=True)
    return result.returncode == 0


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--apk", type=Path, default=ROOT / "inputs/eval.apk")
    p.add_argument("--out", type=Path, required=True, help="New run directory")
    p.add_argument("--model", type=Path, default=ROOT / "tools/local-ai/qwen.gguf")
    p.add_argument("--python", type=Path, default=ROOT / "tools/local-ai/venv/bin/python")
    args = p.parse_args()
    out = args.out.resolve()
    if compute_sha256(args.apk) != APK_HASH or compute_sha256(args.model) != MODEL_HASH:
        sys.exit("APK or model differs from pinned demo")
    out.mkdir(parents=True, exist_ok=False)
    tc = Toolchain.discover(ROOT)
    ex = extract_apk(args.apk, out, tc, attempt_raw_build=False)
    project = out / "project"
    stabilize_project(ex.raw_dir, ex.decoded_dir, args.apk, project, tc,
                      ROOT / "fixtures/Counter", run_builds=False)
    gradle = project / "app/build.gradle"
    config = gradle.read_text()
    # This APK only uses framework APIs and the Java standard library.
    gradle.write_text(config.split("dependencies {")[0])
    folder = project / "app/src/main/java/dudeofx/eval"
    tree = folder / "tParseTree.java"
    idx = SmaliIndex.from_decoded_dir(ex.decoded_dir)
    alignment = [idx.align(m) for f in sorted(folder.glob("*.java"))
                 for m in parse_java_file(f).methods]
    (out / "alignment.json").write_text(json.dumps(
        [(a.expected_descriptor, a.status) for a in alignment], indent=2))
    blocks = {a.java_method.name: a.smali_block.body for a in alignment
              if a.smali_block and a.java_method.file_path == tree}
    original = tree.read_text()
    if check_logic(folder, tree, out / "before"):
        sys.exit("Unexpected clean baseline")
    for name in ("GrabIdentifier", "GrabNumber"):
        method = next(m for m in parse_java_file(tree).methods if m.name == name)
        fixed = reviewed_fix(name, method.source_text, blocks[name])
        tree.write_text(apply_method_replacement(tree.read_text(), method, fixed))

    method = next(m for m in parse_java_file(tree).methods if m.name == "GrabFunction")
    tail = [line for line in blocks[method.name].splitlines()
            if line.strip() and not line.lstrip().startswith(".")][-17:]
    prompt = (HERE / "question.txt").read_text() + "Matching Smali tail from GrabFunction:\n"
    prompt += "\n".join(tail) + "\n"
    base = tree.read_text()
    marker = "                        }\n                        return new tNodeCarrier(func, i);"
    for attempt in (1, 2):
        response = subprocess.run([str(args.python), str(HERE / "local_model.py"), str(args.model)],
                                  input=prompt, text=True, capture_output=True, timeout=240)
        if response.returncode:
            sys.exit(response.stderr)
        (out / f"model-{attempt}.json").write_text(response.stdout)
        answer = json.loads(response.stdout)["answer"].strip()
        statement = answer.removeprefix("```java").removesuffix("```").strip().removesuffix(";")
        print(f"Qwen attempt {attempt}: {statement}", flush=True)
        if not re.fullmatch(r"continue|break|i = i2 \+ 1", statement):
            sys.exit("Unexpected model statement. See saved response.")
        fixed = replace_once(method.source_text, marker, " " * 28 + statement + ";\n" + marker)
        candidate = apply_method_replacement(base, method, fixed)
        tmp = out / tree.name
        val = validate_candidate_patch(base, candidate, method, idx.align(method).smali_block, tmp)
        if not val.accepted:
            sys.exit(str(val.reasons))
        if check_logic(folder, tmp, out / f"attempt-{attempt}"):
            tree.write_text(candidate)
            break
        prompt += (HERE / "feedback.txt").read_text()
    else:
        sys.exit("Repair failed. No APK produced.")
    import difflib
    (out / "repair.diff").write_text("".join(difflib.unified_diff(
        original.splitlines(True), candidate.splitlines(True), "jadx", "repaired")))
    build = run_gradle_task(project, ":app:assembleDebug", tc, out / "assemble.log", timeout=480)
    apk = project / "app/build/outputs/apk/debug/app-debug.apk"
    if not build.ok or not apk.is_file():
        sys.exit(f"Assembly failed. See {out}/assemble.log")
    print(apk, compute_sha256(apk))


if __name__ == "__main__":
    main()
