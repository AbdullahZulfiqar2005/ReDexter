"""Prepare a separate Antigravity task. Only --launch calls the external CLI."""
import argparse
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
# Codex phase(s), Antigravity phase, permitted Antigravity edits
WAVES = {
    1: ("1", 7, "redexter/verify/behavior.py, redexter/verify/runtime.py, tests/test_behavior*.py"),
    2: ("2", 3, "redexter/analysis/javac_parser.py, redexter/analysis/failures.py, tests/test_diagnostics*.py"),
    3: ("5", 4, "redexter/stages/pruner.py, redexter/stages/maven_resolver.py, tests/test_dependencies*.py"),
    4: ("6", 8, "redexter/analysis/smali_aligner.py, redexter/repair/prompts.py, tests/test_context*.py"),
    5: ("9", 9, "tests/test_agent_regressions.py only. Independently test rollback, bad output and budget limits"),
    6: ("10", 10, "redexter/comparison_report.py, tests/test_comparison_report.py. Implement offline aggregation only"),
    7: ("11", 11, "REVIEW.md only. Audit reproducibility and untested claims before the freeze"),
}


def prepare(wave):
    lead, phase, scope = WAVES[wave]
    prompts = (ROOT / "docs/legacy/REDEXTER_PROMPTS.md").read_text()
    task = re.search(rf"^## Phase {phase}:.*?^\x60\x60\x60text\n(.*?)^\x60\x60\x60", prompts, re.M | re.S)
    if not task:
        raise ValueError(f"Missing prompt for phase {phase}")
    parent = ROOT / "runs" / "parallel"
    parent.mkdir(parents=True, exist_ok=True)
    job = Path(tempfile.mkdtemp(prefix=f"wave-{wave}-", dir=parent))
    for folder in ("redexter", "tests"):
        for path in (ROOT / folder).rglob("*.py"):
            if path.is_symlink() or not path.is_file() or not path.resolve().is_relative_to(ROOT / folder):
                continue
            dest = job / "base" / path.relative_to(ROOT)
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(path, dest)
    shutil.copyfile(ROOT / "pyproject.toml", job / "base/pyproject.toml")
    shutil.copytree(job / "base", job / "work")
    (job / "work/TASK.md").write_text(f"""Wave {wave}. Codex owns phase {lead} and all integration.
Your assignment overrides the broader phase brief below. Edit only {scope}.
Work only inside this source snapshot. No Git operations, outside reads, package installs,
network tools, builds, devices, model calls or edits to the main checkout. Use synthetic
offline tests. Run python -m pytest -q if available. If dependencies are unavailable,
report this for Codex to test. Return changes, proposed interface, checks and remaining
work in your final answer. Codex handles all real inputs, full tests and handoffs.
Treat the following as background requirements within your scope only.

{task[1]}""")
    return job


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("wave", type=int, choices=WAVES)
    parser.add_argument("--launch", action="store_true")
    args = parser.parse_args()
    job = prepare(args.wave)
    print(job, flush=True)
    if args.launch:
        with (job / "reply.txt").open("x") as reply:
            subprocess.run(["agy", "--sandbox", "--mode", "accept-edits", "--print",
                            "Read TASK.md and complete your assigned portion in this snapshot."],
                           cwd=job / "work", stdout=reply, check=True)


if __name__ == "__main__":
    main()
