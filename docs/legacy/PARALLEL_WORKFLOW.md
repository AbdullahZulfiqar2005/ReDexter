## Start or resume the paired workflow

> **Historical Java workflow.** These instructions apply to the earlier reconstruction pipeline. For current RSmali work use the [compiler guide](../../docs/rsmali/README.md), [benchmark results](../../benchmarks/RESULTS.md) and [task queue](../../TASKS.md).

**Prompt for Codex**

```text
Lead ReDexter development with Antigravity using docs/legacy/PARALLEL_WORKFLOW.md and docs/legacy/REDEXTER_PROMPTS.md. Start at the first unfinished wave and continue in order. You two own all coding, debugging, integration, tests and handoffs. Keep my existing work intact. I authorize using the installed Antigravity CLI for the scoped source and test snapshots described here. Avoid paid services, CPU model inference and new GPU sessions. Keep me updated on verified results and decisions that genuinely require me.
```

## Assignments

| Wave | Codex in the main checkout | Antigravity in a fresh snapshot |
|---|---|---|
| 1 | Phase 1 automated baseline and build evidence | Phase 7 offline behavior checks and regression tests |
| 2 | Phase 2 checkpoint and replay safety | Phase 3 compiler diagnostic classification and fixtures |
| 3 | Phase 5 resource and Gradle stability | Phase 4 dependency recovery and tests |
| 4 | Phase 6 deterministic Java repair | Phase 8 alignment and compact prompt construction |
| 5 | Phase 9 end-to-end repair and rollback | Phase 9 independent adversarial regression tests using synthetic model responses |
| 6 | Phase 10 comparison runner and measured experiments | Phase 10 offline aggregation and totals tests |
| 7 | Phase 11 release preparation, then frozen evaluation | Phase 11 independent reproducibility review before the freeze |

## Coordinator instructions for Codex

1. Read the phase prompts, inspect git status, active processes, and existing runs/parallel/wave-*/HANDOFF.md files. Resume verified work. Never launch duplicate jobs. Keep the local environment, real logs, APKs, model access, Gradle, emulator and integration in the main checkout. Only Codex edits that checkout.
2. For wave N run `.venv/bin/python scripts/parallel_wave.py N` for a local preview if needed. Run `.venv/bin/python scripts/parallel_wave.py N --launch` once with a short initial tool yield so both agents can work concurrently. Each invocation prints a new job directory. Track the launched directory and session. Preview directories have no reply. The external CLI receives a working copy of Python source and tests, pyproject.toml and TASK.md. Check for sensitive content before sharing. Do not disable permission checks.
3. Work on the Codex assignment while Antigravity runs. For overlapping phases, Codex owns the implementation outside the delegated files. Use the phase briefs for acceptance criteria. Give Antigravity only sanitized examples if it needs additional data. If the CLI is unavailable, preserve partial edits and complete any remaining work yourself. Clearly report who did what.
4. Wait for the job to exit, inspect reply.txt and compare base/ with work/ in that job. Review new files as well as tracked changes. Exclude TASK.md, generated files and unrelated edits. Check for main-checkout changes since the snapshot. Manually integrate reviewed changes using a three-way comparison where necessary. Never copy the entire snapshot over the main tree.
5. Finish every remaining part of both phase prompts, including pipeline and CLI wiring, real-log analysis, device checks and benchmarks where available. Run targeted tests, then `.venv/bin/python -m pytest -q` and applicable integration checks. Fix regressions before advancing dependent tasks. Record blocked checks separately. Never count synthetic tests as real APK results.
6. Write HANDOFF.md in the launched job directory with wave number, status, files, agent contributions, tests, evidence locations, blockers and next action. Link phase handoffs. Keep all artifacts local. In wave 7 complete review and integration before freezing, then leave evaluation inputs and the frozen implementation unchanged.
