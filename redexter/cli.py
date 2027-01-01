"""Command-line interface for ReDexter."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from redexter.analysis.java_parser import (
    build_dependency_graph,
    find_enclosing_method,
    parse_java_file,
)
from redexter.analysis.javac_parser import cluster_and_rank_diagnostics, parse_javac_output
from redexter.analysis.smali_aligner import SmaliIndex
from redexter.config import RepairBudget, Toolchain
from redexter.ledger import (
    AppRecord,
    RunRecord,
    append_app_record,
    append_run_record,
    save_toolchain_manifest,
)
from redexter.repair.loop import run_repair_loop
from redexter.repair.prompts import (
    RepairRequest,
    build_repair_request,
    load_responses_jsonl,
    write_request_jsonl,
)
from redexter.stages.extract import compute_sha256, extract_apk
from redexter.stages.stabilizer import stabilize_project
from redexter.verify.runtime import find_launcher_activity, verify_apk_on_device


def cmd_toolchain(args: argparse.Namespace) -> int:
    tc = Toolchain.discover()
    print(json.dumps(tc.versions, indent=2))
    if args.save:
        out = tc.workspace_root / "manifests/toolchain.json"
        save_toolchain_manifest(out, tc.versions)
        print(f"Saved toolchain manifest to {out}")
    return 0


def cmd_extract(args: argparse.Namespace) -> int:
    tc = Toolchain.discover()
    apk = Path(args.apk).resolve()
    run_dir = Path(args.run_dir).resolve()
    res = extract_apk(
        apk_path=apk,
        run_dir=run_dir,
        toolchain=tc,
        attempt_raw_build=not args.skip_raw_build,
        force=args.force,
    )
    print(f"APK SHA-256: {res.sha256}")
    print(f"Raw export:  {res.raw_dir}")
    print(f"Decoded:     {res.decoded_dir}")
    if res.raw_build is not None:
        print(f"Raw build:   exit={res.raw_build.exit_code} ({res.raw_build.seconds}s)")
        if args.app_id:
            append_run_record(
                tc.workspace_root / "results/runs.csv",
                RunRecord(
                    run_id=f"{args.app_id}_A_raw",
                    app_id=args.app_id,
                    arm="A_raw",
                    toolchain_id="local-v1",
                    stage="raw_assemble",
                    first_error=res.raw_build.first_error_line(),
                    exit_code=res.raw_build.exit_code,
                    build="pass" if res.raw_build.ok else "fail",
                    seconds=res.raw_build.seconds,
                    log_path=str(res.raw_build.log_path or ""),
                ),
            )
    return 0


def cmd_stabilize(args: argparse.Namespace) -> int:
    tc = Toolchain.discover()
    run_dir = Path(args.run_dir).resolve()
    apk = Path(args.apk).resolve()
    ref_wrapper = Path(args.wrapper_from).resolve() if args.wrapper_from else None
    report = stabilize_project(
        raw_dir=run_dir / "raw",
        decoded_dir=run_dir / "decoded",
        apk_path=apk,
        work_dir=run_dir / "deterministic",
        toolchain=tc,
        reference_wrapper_dir=ref_wrapper,
        run_builds=not args.no_build,
    )
    print(f"Package: {report.app_package} (min={report.min_sdk}, target={report.target_sdk}, compile={report.compile_sdk})")
    for act in report.actions:
        print(f"  - {act}")
    final_stage = "stabilized"
    final_res = None
    for name, b in [
        ("processDebugResources", report.resource_build),
        ("compileDebugJavaWithJavac", report.javac_build),
        ("assembleDebug", report.assemble_build),
    ]:
        if b is not None:
            print(f"Stage {name}: exit={b.exit_code} ({b.seconds}s)")
            final_stage = name
            final_res = b

    if args.app_id and final_res is not None:
        append_app_record(
            tc.workspace_root / "manifests/apps.csv",
            AppRecord(
                app_id=args.app_id,
                package=report.app_package,
                version_code="",
                apk_sha256=compute_sha256(apk),
                split="unassigned",
            ),
        )
        append_run_record(
            tc.workspace_root / "results/runs.csv",
            RunRecord(
                run_id=f"{args.app_id}_B_deterministic",
                app_id=args.app_id,
                arm="B_deterministic",
                toolchain_id="local-v1",
                stage=final_stage,
                first_error=final_res.first_error_line(),
                exit_code=final_res.exit_code,
                build="pass" if (report.assemble_build and report.assemble_build.ok) else "fail",
                seconds=sum(
                    b.seconds
                    for b in (report.resource_build, report.javac_build, report.assemble_build)
                    if b is not None
                ),
                log_path=str(final_res.log_path or ""),
            ),
        )
    return 0 if args.no_build or (report.assemble_build and report.assemble_build.ok) else 1


def cmd_align(args: argparse.Namespace) -> int:
    java_root = Path(args.java_dir).resolve()
    decoded_dir = Path(args.decoded_dir).resolve()
    idx = SmaliIndex.from_decoded_dir(decoded_dir)
    matched = unresolved = ambiguous = 0
    for jf in sorted(java_root.rglob("*.java")):
        summary = parse_java_file(jf)
        for m in summary.methods:
            res = idx.align(m)
            if res.status == "matched":
                matched += 1
            elif res.status == "ambiguous":
                ambiguous += 1
            else:
                unresolved += 1
            if args.verbose:
                print(f"[{res.status}] {res.expected_descriptor}")
    print(f"Alignment summary: matched={matched}, ambiguous={ambiguous}, unresolved={unresolved}")
    return 0


def cmd_export_requests(args: argparse.Namespace) -> int:
    """Export paired C_java_only and D_java_plus_smali JSONL repair requests for Colab."""
    project_dir = Path(args.project_dir).resolve()
    decoded_dir = Path(args.decoded_dir).resolve()
    javac_log = Path(args.javac_log).resolve()
    out_path = Path(args.out).resolve()

    diags = parse_javac_output(javac_log.read_text(encoding="utf-8", errors="replace"))
    if not diags:
        print("No javac diagnostics found in", javac_log)
        return 1

    java_root = project_dir / "app/src/main/java"
    dep_graph = build_dependency_graph(java_root)
    clusters = cluster_and_rank_diagnostics(diags, dep_graph)
    smali_idx = SmaliIndex.from_decoded_dir(decoded_dir)

    requests: list[RepairRequest] = []
    seen_methods: set[str] = set()
    for cluster in clusters:
        fpath = Path(cluster.root_file)
        if not fpath.is_file():
            continue
        file_text = fpath.read_text(encoding="utf-8", errors="replace")
        rel_file = str(fpath.resolve().relative_to(project_dir))
        for d in cluster.diagnostics:
            m = find_enclosing_method(fpath, d.line)
            if m is None:
                continue
            mkey = f"{m.class_fqn}::{m.name}({','.join(m.param_types)}){m.return_type}"
            if mkey in seen_methods:
                continue
            seen_methods.add(mkey)
            al = smali_idx.align(m)
            m_diags = [x for x in cluster.diagnostics if m.start_line <= x.line <= m.end_line]
            neighbors = [
                f"{nm.return_type} {nm.name}({', '.join(nm.param_types)})"
                for nm in parse_java_file(fpath).methods
                if nm.class_fqn == m.class_fqn and nm.start_byte != m.start_byte
            ]
            for arm in ("C_java_only", "D_java_plus_smali"):
                req = build_repair_request(
                    run_id=f"{args.app_id}_pilot",
                    app_hash=args.app_hash,
                    arm=arm,
                    java_method=m,
                    file_relpath=rel_file,
                    file_text=file_text,
                    diagnostics=m_diags,
                    neighbor_signatures=neighbors,
                    attempt=1,
                    smali_block=al.smali_block if al.status == "matched" else None,
                )
                requests.append(req)
            if len(seen_methods) >= args.max_methods:
                break
        if len(seen_methods) >= args.max_methods:
            break

    write_request_jsonl(out_path, requests)
    print(f"Exported {len(requests)} paired C/D requests ({len(seen_methods)} methods) to {out_path}")
    return 0


def cmd_apply_responses(args: argparse.Namespace) -> int:
    """Replay saved Colab responses.jsonl through the budgeted, anti-cheating repair loop."""
    tc = Toolchain.discover()
    responses = load_responses_jsonl(Path(args.responses).resolve())
    rep = run_repair_loop(
        project_dir=Path(args.project_dir).resolve(),
        decoded_dir=Path(args.decoded_dir).resolve(),
        run_id=args.run_id,
        app_hash=args.app_hash,
        arm=args.arm,
        toolchain=tc,
        model_fn=lambda req: responses.get(req.request_id),
        budget=RepairBudget(),
        artifacts_dir=Path(args.artifacts_dir).resolve() if args.artifacts_dir else None,
    )
    print(
        f"Replay complete: clean_build={rep.clean_build} stop={rep.stop_reason} "
        f"patches={rep.accepted_patches}/{rep.proposals_used} tokens={rep.total_tokens} ({rep.elapsed_seconds}s)"
    )
    return 0 if rep.clean_build else 1


def cmd_verify(args: argparse.Namespace) -> int:
    """Stage 4: Install, launch, monkey smoke-test, and check logcat FATAL EXCEPTION."""
    tc = Toolchain.discover()
    launcher = ""
    if args.manifest:
        launcher = find_launcher_activity(Path(args.manifest).resolve(), args.package)
    res = verify_apk_on_device(
        apk_path=Path(args.apk).resolve(),
        package=args.package,
        toolchain=tc,
        launcher_component=launcher,
        device_serial=args.device,
        monkey_events=args.events,
        log_path=Path(args.log_path).resolve() if args.log_path else None,
    )
    print(
        f"Verify [{res.package}] device={res.device_serial or 'none'} "
        f"installed={res.installed} launched={res.launched} fatals={len(res.fatal_exceptions)} "
        f"boot_passed={res.boot_passed} ({res.notes})"
    )
    return 0 if res.boot_passed else 1


def cmd_compare_behavior(args: argparse.Namespace) -> int:
    """Compare original vs rebuilt APK behavior on dedicated redexter28 emulator."""
    from redexter.verify.behavior import compare_apk_behavior

    tc = Toolchain.discover()
    comp = compare_apk_behavior(
        original_apk=Path(args.original_apk).resolve(),
        rebuilt_apk=Path(args.rebuilt_apk).resolve(),
        package=args.package,
        out_dir=Path(args.out).resolve(),
        toolchain=tc,
    )
    overlap = "unmeasured" if comp.ui_text_overlap_ratio is None else f"{comp.ui_text_overlap_ratio:.1%}"
    print(
        f"Behavior [{comp.package}] avd={comp.avd_name} launch_match={comp.launch_match} "
        f"zero_crashes={comp.zero_crashes_rebuilt} ui_overlap={overlap} "
        f"passed={comp.passed}"
    )
    return 0 if comp.passed else 1


def cmd_agent(args: argparse.Namespace) -> int:
    """Run the true multi-tool coding agent via Colab (Ollama/Transformers) or Codex CLI."""
    import os
    from redexter.colab import Colab
    from redexter.repair.agent import run_multi_tool_agent
    from redexter.repair.codex_backend import run_codex_agent

    tc = Toolchain.discover()
    out_dir = Path(args.artifacts_dir).resolve() if args.artifacts_dir else Path(args.project_dir).resolve().parent
    backend = getattr(args, "backend", "colab")

    if backend == "codex":
        rep = run_codex_agent(
            project_dir=Path(args.project_dir).resolve(),
            decoded_dir=Path(args.decoded_dir).resolve(),
            run_id=args.run_id,
            toolchain=tc,
            artifacts_dir=out_dir,
        )
    else:
        if backend == "ollama":
            os.environ["REDEXTER_BACKEND"] = "ollama"
        client = Colab(sys.executable, out_dir, use_cli=True)
        try:
            rep = run_multi_tool_agent(
                project_dir=Path(args.project_dir).resolve(),
                decoded_dir=Path(args.decoded_dir).resolve(),
                run_id=args.run_id,
                toolchain=tc,
                chat_fn=client.chat,
                max_steps=args.max_steps,
                artifacts_dir=out_dir,
            )
        finally:
            client.close()
    print(
        f"Agent [{rep.run_id}]: clean={rep.clean_build} assembled={rep.assembled} "
        f"steps={rep.steps_used} edits={rep.edits_applied} tokens={rep.total_tokens} ({rep.elapsed_seconds}s)"
    )
    if rep.apk_path:
        print(f"Rebuilt APK: {rep.apk_path}")
    return 0 if rep.assembled else 1


def cmd_pipeline(args):
    from redexter.pipeline import experiment
    from redexter.colab import Colab

    if args.manifest:
        apps = json.loads(Path(args.manifest).read_text())
    else:
        apps = [{"app_id": Path(args.apk).stem, "apk": args.apk}]
    out = Path(args.out)
    if getattr(args, "colab_cli", False):
        client = Colab(sys.executable, out, use_cli=True)
    elif args.colab_python:
        client = Colab(args.colab_python, out, use_cli=False)
    else:
        client = None
    try:
        results, pending = experiment(apps, out, Toolchain.discover(),
            responses=Path(args.responses) if args.responses else None, infer=client,
            compare=args.command == "compare", verify_emulator=getattr(args, "verify_emulator", False))
    finally:
        if client:
            client.close()
    if pending:
        print(f"Waiting for Colab: {len(pending)} requests in {out / 'requests.jsonl'}")
        return 2
    return 0 if args.command == "compare" or all(
        arm["assembled"] for row in results.values() for arm in row["arms"].values()) else 1


def build_parser() -> argparse.ArgumentParser:
    from redexter.rsmali.cli import configure

    p = argparse.ArgumentParser(prog="redexter", description="ReDexter Android APK Reconstruction Engine")
    sub = p.add_subparsers(dest="command", required=True)
    from redexter.apk import configure as configure_apk
    configure_apk(sub.add_parser("apk", help="Import and rebuild an authorized APK in private Colab"))
    configure(sub.add_parser("rsmali", help="Edit a supported subset of Smali offline"))

    for name in ("reconstruct", "compare"):
        pipeline = sub.add_parser(name, help="Run a single reconstruction or paired Java vs Smali study")
        source = pipeline.add_mutually_exclusive_group(required=True)
        source.add_argument("--apk")
        source.add_argument("--manifest", help="JSON list of pilot APKs")
        pipeline.add_argument("--out", required=True, help="Dedicated experiment directory")
        pipeline.add_argument("--colab-cli", action="store_true",
                              help="Zero-browser Colab GPU execution via official google-colab-cli")
        pipeline.add_argument("--colab-python", help="Interpreter with colab-mcp for automatic GPU execution")
        pipeline.add_argument("--responses", help="Import a Colab batch and resume")
        pipeline.add_argument("--verify-emulator", action="store_true",
                              help="Compare assembled APKs against original on dedicated redexter28 emulator")
        pipeline.set_defaults(func=cmd_pipeline)

    p_tc = sub.add_parser("toolchain", help="Inspect and record toolchain versions")
    p_tc.add_argument("--save", action="store_true", help="Write manifests/toolchain.json")
    p_tc.set_defaults(func=cmd_toolchain)

    p_ex = sub.add_parser("extract", help="Stage 0: Hash, JADX export, Apktool decode, untouched build")
    p_ex.add_argument("--apk", required=True)
    p_ex.add_argument("--run-dir", required=True)
    p_ex.add_argument("--app-id", default="")
    p_ex.add_argument("--skip-raw-build", action="store_true")
    p_ex.add_argument("--force", action="store_true")
    p_ex.set_defaults(func=cmd_extract)

    p_st = sub.add_parser("stabilize", help="Stages 1 & 2: Library pruning + Resource/Gradle stabilization")
    p_st.add_argument("--apk", required=True)
    p_st.add_argument("--run-dir", required=True)
    p_st.add_argument("--app-id", default="")
    p_st.add_argument("--wrapper-from", default="fixtures/Counter")
    p_st.add_argument("--no-build", action="store_true")
    p_st.set_defaults(func=cmd_stabilize)

    p_al = sub.add_parser("align", help="Verify Java-to-Smali method alignment on a project")
    p_al.add_argument("--java-dir", required=True)
    p_al.add_argument("--decoded-dir", required=True)
    p_al.add_argument("-v", "--verbose", action="store_true")
    p_al.set_defaults(func=cmd_align)

    p_er = sub.add_parser("export-requests", help="Export paired C/D JSONL repair requests for Colab")
    p_er.add_argument("--project-dir", required=True)
    p_er.add_argument("--decoded-dir", required=True)
    p_er.add_argument("--javac-log", required=True)
    p_er.add_argument("--app-id", required=True)
    p_er.add_argument("--app-hash", default="unknown")
    p_er.add_argument("--out", required=True)
    p_er.add_argument("--max-methods", type=int, default=12)
    p_er.set_defaults(func=cmd_export_requests)

    p_ar = sub.add_parser("apply-responses", help="Apply saved Colab responses.jsonl with anti-cheating & rollback")
    p_ar.add_argument("--project-dir", required=True)
    p_ar.add_argument("--decoded-dir", required=True)
    p_ar.add_argument("--responses", required=True)
    p_ar.add_argument("--arm", choices=["C_java_only", "D_java_plus_smali"], required=True)
    p_ar.add_argument("--run-id", required=True)
    p_ar.add_argument("--app-hash", default="unknown")
    p_ar.add_argument("--artifacts-dir", default="")
    p_ar.set_defaults(func=cmd_apply_responses)

    p_vf = sub.add_parser("verify", help="Stage 4: Install, launch, smoke test, and check crashes on device/emulator")
    p_vf.add_argument("--apk", required=True)
    p_vf.add_argument("--package", required=True)
    p_vf.add_argument("--manifest", default="")
    p_vf.add_argument("--device", default="")
    p_vf.add_argument("--events", type=int, default=50)
    p_vf.add_argument("--log-path", default="")
    p_vf.set_defaults(func=cmd_verify)

    p_cb = sub.add_parser("compare-behavior", help="Compare original vs rebuilt APK on dedicated redexter28 emulator")
    p_cb.add_argument("--original-apk", required=True)
    p_cb.add_argument("--rebuilt-apk", required=True)
    p_cb.add_argument("--package", required=True)
    p_cb.add_argument("--out", required=True)
    p_cb.set_defaults(func=cmd_compare_behavior)

    p_ag = sub.add_parser("agent", help="Run multi-tool ReDexter coding agent (colab, ollama, or codex)")
    p_ag.add_argument("--project-dir", required=True)
    p_ag.add_argument("--decoded-dir", required=True)
    p_ag.add_argument("--run-id", required=True)
    p_ag.add_argument("--backend", choices=["colab", "ollama", "codex"], default="colab")
    p_ag.add_argument("--max-steps", type=int, default=30)
    p_ag.add_argument("--artifacts-dir", default="")
    p_ag.set_defaults(func=cmd_agent)

    return p


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and str(argv[0]).lower().endswith(".apk"):
        argv.insert(0, "apk")
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
