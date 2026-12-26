"""Reproducible build checkpoints and paired APK reconstruction experiments."""
from dataclasses import asdict
import json
from pathlib import Path
from redexter.config import Toolchain
from redexter.stages.extract import compute_sha256, extract_apk
from redexter.stages.stabilizer import stabilize_project
from redexter.analysis.javac_parser import parse_javac_output
from redexter.analysis.java_parser import parse_java_file
from redexter.analysis.smali_aligner import SmaliIndex


def write_json(path, obj):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(obj, indent=2, default=str) + "\n")
    tmp.replace(path)


def baseline(apk, root, tc, reuse=None):
    apk = apk.resolve()
    root = root.resolve()
    root.mkdir(parents=True, exist_ok=False)
    if reuse:
        if compute_sha256(apk) != (reuse / "input.sha256").read_text().split()[0]:
            raise ValueError("Extraction hash mismatch")
        for name in ("raw", "decoded"):
            (root / name).symlink_to((reuse / name).resolve(), target_is_directory=True)
    ex = extract_apk(apk, root, tc, attempt_raw_build=False)
    rep = stabilize_project(ex.raw_dir, ex.decoded_dir, apk, root / "B", tc,
                            tc.workspace_root / "fixtures/Counter")
    idx = SmaliIndex.from_decoded_dir(ex.decoded_dir)
    counts = {}
    for file in sorted((rep.work_dir / "app/src/main/java").rglob("*.java")):
        for method in parse_java_file(file).methods:
            key = idx.align(method).status
            counts[key] = counts.get(key, 0) + 1
    build = rep.assemble_build or rep.javac_build or rep.resource_build
    data = dict(apk_sha256=ex.sha256, package=rep.app_package, versions=tc.versions,
                actions=rep.actions, stage=build.task, exit_code=build.exit_code,
                errors=len(parse_javac_output(build.combined_output)),
                alignment=counts, assembled=bool(rep.assemble_build and rep.assemble_build.ok
                    and (root / "B/app/build/outputs/apk/debug/app-debug.apk").is_file()))
    write_json(root / "baseline.json", data)
    print(root.name, data["stage"], data["exit_code"], data["errors"], flush=True)
    return data


from redexter.config import RepairBudget
from redexter.repair.loop import run_repair_loop
from redexter.repair.prompts import load_responses_jsonl, write_request_jsonl
from redexter.stages.builder import BuildResult, run_gradle_task, save_checkpoint

ARMS = ("C_java_only", "D_java_plus_smali")
APK_PATH = Path("app/build/outputs/apk/debug/app-debug.apk")


def run_arm(root, arm, info, tc, callback, budget, aligned_only):
    """Replay from immutable B so a stopped batch never double-applies a change."""
    project = root / arm
    artifacts = root / "reports"
    if info["assembled"]:
        return {"status": "already_built", "assembled": True, "apk": str(root / "B" / APK_PATH)}
    if info["stage"] != ":app:compileDebugJavaWithJavac" or not info["errors"]:
        return {"status": "blocked_before_repair", "assembled": False, "stage": info["stage"]}
    save_checkpoint(root / "B", project)
    log = (root / "logs_deterministic/02_javac.log").read_text()
    initial = BuildResult(info["stage"], info["exit_code"], 0,
                          log.replace(str(root / "B"), str(project)), "")
    report = run_repair_loop(
        project_dir=project, decoded_dir=root / "decoded", run_id=root.name,
        app_hash=info["apk_sha256"], arm=arm, toolchain=tc, model_fn=callback,
        artifacts_dir=artifacts, budget=budget, app_prefix=info["package"],
        initial_build=initial, aligned_only=aligned_only)
    pending = report.stop_reason == "model_returned_none"
    result = dict(status="awaiting_colab" if pending else report.stop_reason,
                  java_compiled=report.clean_build, assembled=False,
                  proposals=report.proposals_used - int(pending), patches=report.accepted_patches,
                  tokens=report.total_tokens, seconds=report.elapsed_seconds)
    if report.clean_build:
        build = run_gradle_task(project, ":app:assembleDebug", tc, artifacts / f"{arm}_assemble.log")
        result["assembled"] = build.ok and (project / APK_PATH).is_file()
        result["status"] = "assembled" if result["assembled"] else "packaging_failed"
        if result["assembled"]:
            result["apk"] = str(project / APK_PATH)
    return result


def experiment(apps, out, tc, responses=None, infer=None, compare=True, budget=None, verify_emulator=False):
    """Run a paired cohort, or a single D reconstruction, with a durable response journal."""
    budget = budget or RepairBudget()
    out = out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    journal = out / "responses.jsonl"
    saved = load_responses_jsonl(journal)
    if responses is not None:
        if not responses.is_file():
            raise FileNotFoundError(responses)
        for rid, value in load_responses_jsonl(responses).items():
            if rid in saved and saved[rid] != value:
                raise ValueError(f"Conflicting response {rid}")
            saved[rid] = value
    pending, results = [], {}
    seen = set(load_responses_jsonl(journal))
    models = set()

    def request(req):
        resp = saved.get(req.request_id)
        if resp is None and infer:
            resp = infer(req)
        if resp is None:
            pending.append(req)
            return None
        if (resp.request_id, resp.source_hash, resp.arm) != (req.request_id, req.source_hash, req.arm):
            raise ValueError("Response does not match current request")
        models.add(resp.model_id)
        if len(models) > 1:
            raise ValueError("Mixed model revisions in one comparison")
        if req.request_id not in seen:
            with journal.open("a") as f:
                f.write(json.dumps(asdict(resp)) + "\n")
            seen.add(req.request_id)
        return resp

    for index, app in enumerate(apps):
        name = app["app_id"]
        if Path(name).name != name or name in ("", ".", "..") or name in results:
            raise ValueError("Invalid or duplicate app ID")
        apk = Path(app["apk"])
        root = out / name
        digest = compute_sha256(apk)
        if digest != app.get("sha256", digest):
            raise ValueError(f"APK hash mismatch for {name}")
        checkpoint = root / "baseline.json"
        info = json.loads(checkpoint.read_text()) if checkpoint.exists() else baseline(apk, root, tc)
        if info["apk_sha256"] != digest:
            raise ValueError("Different APK at checkpoint. Use a fresh output directory.")
        row = results[name] = {"B": info, "arms": {}}
        arms = (ARMS if index % 2 == 0 else ARMS[::-1]) if compare else ARMS[1:]
        for arm in arms:
            arm_res = run_arm(root, arm, info, tc, request, budget, compare)
            if verify_emulator and arm_res.get("assembled") and arm_res.get("apk"):
                from redexter.verify.behavior import compare_apk_behavior
                try:
                    beh = compare_apk_behavior(
                        original_apk=apk,
                        rebuilt_apk=Path(arm_res["apk"]),
                        package=info["package"],
                        out_dir=root / "behavior" / arm,
                        toolchain=tc,
                    )
                    arm_res["behavior_passed"] = beh.passed
                    arm_res["ui_overlap"] = beh.ui_text_overlap_ratio
                    arm_res["behavior_report"] = str(root / "behavior" / arm / "behavior_report.json")
                except Exception as exc:
                    arm_res["behavior_passed"] = False
                    arm_res["behavior_error"] = str(exc)
            row["arms"][arm] = arm_res
            print(name, arm, row["arms"][arm]["status"], flush=True)
        write_json(out / "summary.json", results)
        write_request_jsonl(out / "requests.jsonl", pending)
    if compare:
        counts = dict(both=0, only_C=0, only_D=0, neither=0, pending=0)
        beh_counts = dict(both=0, only_C=0, only_D=0, neither=0, pending=0)
        for row in results.values():
            c, d = (row["arms"][arm] for arm in ARMS)
            if "awaiting_colab" in (c["status"], d["status"]):
                counts["pending"] += 1
                beh_counts["pending"] += 1
            else:
                counts[("neither", "only_D", "only_C", "both")[2 * c["assembled"] + d["assembled"]]] += 1
                if verify_emulator:
                    cb = bool(c.get("behavior_passed"))
                    db = bool(d.get("behavior_passed"))
                    beh_counts[("neither", "only_D", "only_C", "both")[2 * cb + db]] += 1
        write_json(out / "comparison.json", dict(
            enrolled=len(results),
            apk_builds=counts,
            model_ids=sorted(models),
            budget=asdict(budget),
            behavior=beh_counts if verify_emulator else "not_measured",
        ))
    return results, pending
