## Phase 1: Establish what ReDexter can rebuild automatically

> **Historical Java workflow.** These instructions apply to the earlier reconstruction pipeline. For current RSmali work use the [compiler guide](../../docs/rsmali/README.md), [benchmark results](../../benchmarks/RESULTS.md) and [task queue](../../TASKS.md).

**Prompt:**

```text
Work in the current ReDexter checkout. Inspect git status and the existing tests and run logs first. Preserve user changes and prior runs. Use fresh output directories, authorized inputs and sequential local builds. No local CPU inference, paid APIs or new cloud sessions. Implement this phase only.

Inspect redexter/pipeline.py, stages/extract.py, stages/builder.py and cli.py. Add a deterministic-only CLI workflow that actually runs the untouched JADX export build (A) and the stabilized build (B) in isolated directories. The current baseline skips the raw build. Preserve the existing repair commands. Record the source revision and local changes, APK hash, tool versions, configuration, stage, elapsed time, exit status, logs and fresh output APK hash. A stale APK must never count as success.

Run the Counter round trip first, then manifests/pilots.json and manifests/eval_15.json as development data. Keep every enrolled app in the report, including missing inputs, blocked stages and timeouts. Separate automatic, human-assisted and unknown historical outcomes. Reconcile the frozen eval_15 results and later claims against available evidence without editing historical reports. Produce a machine-readable baseline and a table of the most common first failures. Test both a raw failure followed by B success and a stale output after failure.

Run .venv/bin/python -m pytest -q and the relevant integration checks. Save a concise handoff under runs/phase-01/<unique-run-id>/HANDOFF.md with changed files, commands, evidence paths, results, blockers and the next step. Report what you actually verified.
```

## Phase 2: Make interrupted runs safe to resume

**Prompt:**

```text
Work in the current ReDexter checkout. Inspect git status and the previous phase’s artifacts first. Preserve user changes and prior runs. Use fresh output directories, authorized inputs and sequential local builds. No local CPU inference, paid APIs or new cloud sessions. Implement this phase only.

Review redexter/pipeline.py, stages/builder.py, repair/prompts.py and the Phase 1 outputs. Implement safe resume for baseline and repair runs. Bind reusable checkpoints to the APK, effective code, toolchain, configuration and completed stage. Validate model revision, prompt, arm, source and request identity before replay. Keep the stabilized project immutable. Give each arm an isolated working copy. Preserve incompatible or incomplete checkpoints and explain how to resume in a new directory.

Use recorded or synthetic responses to interrupt and resume a two-app comparison. Test a changed budget, stale source, truncated journal, duplicate response and interrupted baseline. Demonstrate that completed work is reused only when compatible, no patch or completed inference request is duplicated, and resumed results match uninterrupted results apart from timing. Keep pending outcomes distinct from failures.

Run .venv/bin/python -m pytest -q and the relevant integration checks. Save a concise handoff under runs/phase-02/<unique-run-id>/HANDOFF.md with changed files, commands, evidence paths, results, blockers and the next step. Report what you actually verified.
```

## Phase 3: Identify the failures that block the most applications

**Prompt:**

```text
Work in the current ReDexter checkout. Inspect git status and the previous phase’s artifacts first. Preserve user changes and prior runs. Use fresh output directories, authorized inputs and sequential local builds. No local CPU inference, paid APIs or new cloud sessions. Implement this phase only.

Use the saved development logs to improve redexter/analysis/javac_parser.py and pipeline reporting. Classify extraction, Gradle configuration, dependency resolution, resource processing, Java compilation, packaging and infrastructure failures. Group repeated diagnostics by likely cause and retain file, location and original evidence. Mark capped diagnostic counts and unknown causes explicitly. Distinguish failures inside methods from class, field, import and generated-code problems.

Build a report ranking failure groups by distinct apps blocked. Manually check a sample against the raw logs. Create minimal synthetic regression fixtures for the top three recurring causes, including one case with cascading errors. Test that a truncated or unparseable log cannot appear clean. Record which fixes would benefit multiple apps and which require more evidence.

Run .venv/bin/python -m pytest -q and the relevant integration checks. Save a concise handoff under runs/phase-03/<unique-run-id>/HANDOFF.md with changed files, commands, evidence paths, results, blockers and the next step. Report what you actually verified.
```

## Phase 4: Recover dependencies without deleting needed code

**Prompt:**

```text
Work in the current ReDexter checkout. Inspect git status and the previous phase’s artifacts first. Preserve user changes and prior runs. Use fresh output directories, authorized inputs and sequential local builds. No local CPU inference, paid APIs or new cloud sessions. Implement this phase only.

Use the Phase 3 evidence to improve redexter/stages/pruner.py and maven_resolver.py. Audit every decision that replaces bundled Java with a library. Check package ownership, version metadata, class and member references, and compatibility with the selected artifact. Handle stripped metadata, mixed app/library namespaces and renamed library classes conservatively. If a replacement cannot be justified, preserve the original tree and explain the unresolved dependency. Record exact coordinates and evidence for reproducible offline replay.

Try each uncertain replacement in a disposable copy. Roll back on new unresolved references or an earlier build failure. Add fixtures for a valid replacement, ambiguous match, missing artifact and incompatible renamed symbols. Rebuild affected development apps and report gains and regressions against Phase 1. Avoid app-specific exceptions, dummy classes and silently dropping app code.

Run .venv/bin/python -m pytest -q and the relevant integration checks. Save a concise handoff under runs/phase-04/<unique-run-id>/HANDOFF.md with changed files, commands, evidence paths, results, blockers and the next step. Report what you actually verified.
```

## Phase 5: Stabilize Android resources and Gradle builds

**Prompt:**

```text
Work in the current ReDexter checkout. Inspect git status and the previous phase’s artifacts first. Preserve user changes and prior runs. Use fresh output directories, authorized inputs and sequential local builds. No local CPU inference, paid APIs or new cloud sessions. Implement this phase only.

Review redexter/stages/stabilizer.py, enums.py and builder.py against the remaining development failures. Prioritize recurring resource, manifest and build configuration problems by affected app count. Implement the smallest general fixes supported by the original decoded resources and installed toolchain. Preserve resource qualifiers, IDs, custom attributes, styles, launcher declarations and app-owned resources. Record each rule, affected files and justification. Never make a build pass by removing features or silently changing required SDK behavior.

Add positive and negative fixtures for each changed rule. Apply stabilization twice and compare normalized project files for unintended changes. Run resource processing and Java compilation separately on affected apps and previously passing controls. Report exact stage transitions, regressions and unresolved causes. If all resources already pass, focus on preservation checks and regression coverage.

Run .venv/bin/python -m pytest -q and the relevant integration checks. Save a concise handoff under runs/phase-05/<unique-run-id>/HANDOFF.md with changed files, commands, evidence paths, results, blockers and the next step. Report what you actually verified.
```

## Phase 6: Repair recurring Java errors before using a model

**Prompt:**

```text
Work in the current ReDexter checkout. Inspect git status and the previous phase’s artifacts first. Preserve user changes and prior runs. Use fresh output directories, authorized inputs and sequential local builds. No local CPU inference, paid APIs or new cloud sessions. Implement this phase only.

Use the ranked development diagnostics to improve deterministic Java recovery in redexter/stages and redexter/analysis. Select common remaining failures such as invalid synthetic constructs, anonymous initializers or Kotlin-generated calls only where evidence supports a general transformation. Use syntax-aware matching and verify scope, types, argument order and side effects. Preserve expressions when the intended behavior is ambiguous. Explain every skipped transformation.

Implement guarded edits on disposable copies with rollback and per-rule logs. Add minimal failing examples, valid lookalikes that must stay unchanged and executable checks for outputs or side effects. Compare each rule enabled versus disabled on the same development inputs. Measure Java compilation and APK assembly separately. Reject edits that merely hide errors, replace logic with constants or disable features. Report which remaining failures actually need model assistance.

Run .venv/bin/python -m pytest -q and the relevant integration checks. Save a concise handoff under runs/phase-06/<unique-run-id>/HANDOFF.md with changed files, commands, evidence paths, results, blockers and the next step. Report what you actually verified.
```

## Phase 7: Detect rebuilt applications that behave incorrectly

**Prompt:**

```text
Work in the current ReDexter checkout. Inspect git status and the previous phase’s artifacts first. Preserve user changes and prior runs. Use fresh output directories, authorized inputs and sequential local builds. No local CPU inference, paid APIs or new cloud sessions. Implement this phase only.

Improve redexter/verify/behavior.py, verify/runtime.py and pipeline reporting. Restrict device operations to the verified disposable redexter28 emulator. Separate installation, foreground launch, crash detection, UI capture and functional assertions. Empty or failed UI captures must yield insufficient evidence. Never treat matching text alone as functional correctness. Run the same deterministic actions on original and rebuilt APKs from equivalent clean states. Record expected and observed outputs, screenshots or UI dumps, and explicit pass, fail, blocked and unmeasured states.

Implement Counter increment, decrement and reset checks where supported. Inspect the UnitConverterUltimate gas-mark pilot and add a differential regression test below, at and above the reported 275°F boundary using verified original outputs. Include a deliberately incorrect synthetic fixture that compiles and launches but fails a functional assertion. Run offline tests and available emulator checks. If the dedicated emulator is unavailable, identify exactly what remains unverified.

Run .venv/bin/python -m pytest -q and the relevant integration checks. Save a concise handoff under runs/phase-07/<unique-run-id>/HANDOFF.md with changed files, commands, evidence paths, results, blockers and the next step. Report what you actually verified.
```

## Phase 8: Improve repair selection and test whether Smali helps

**Prompt:**

```text
Work in the current ReDexter checkout. Inspect git status and the previous phase’s artifacts first. Preserve user changes and prior runs. Use fresh output directories, authorized inputs and sequential local builds. No local CPU inference, paid APIs or new cloud sessions. Use only an already authorized GPU session for live inference. Implement this phase only.

Review redexter/analysis/smali_aligner.py, repair/prompts.py, repair/loop.py and repair/validator.py. Measure alignment coverage specifically for failing methods. Distinguish exact, ambiguous and missing matches. Test overloads, nested classes, constructors, arrays and renamed symbols. Never inject an uncertain match. Keep the existing Java-only and raw aligned Smali modes reproducible. Add an optional compact context mode that retains relevant branch conditions, constants and invoked method signatures with links to the original instructions. Record truncation and fall back explicitly if evidence cannot fit.

Compare modes on identical eligible development cases with the same model settings and budgets. Record prompt size, skipped cases, compile progress, assembly and functional checks. Use synthetic or recorded responses for offline control-flow tests only. Report real inference separately and keep the new mode experimental unless measured results support it. Check that Java-only prompts receive no Smali context.

Run .venv/bin/python -m pytest -q and the relevant integration checks. Save a concise handoff under runs/phase-08/<unique-run-id>/HANDOFF.md with changed files, commands, evidence paths, results, blockers and the next step. Report what you actually verified.
```

## Phase 9: Make autonomous repair reliable from start to finish

**Prompt:**

```text
Work in the current ReDexter checkout. Inspect git status and the previous phase’s artifacts first. Preserve user changes and prior runs. Use fresh output directories, authorized inputs and sequential local builds. No local CPU inference, paid APIs or new cloud sessions. Use only an already authorized GPU session for live inference. Implement this phase only.

Integrate the useful capabilities of redexter/repair/agent.py with the reconstruct workflow in cli.py and pipeline.py behind an explicit strategy option. Route failures to the appropriate deterministic stage first. Use a bounded repair loop for supported unresolved cases and stop with an actionable reason for unsupported cases. Share validation, isolated candidate builds, rollback, budget accounting and journaling across repair paths. Keep model edits inside approved project source files. Reject placeholders, removed functionality, repeated edits and changes that weaken validation.

Test repeated proposals, misleading diagnostic reductions, timeouts, failed packaging and rollback after a behavioral regression. Run a fresh single-command reconstruction on Counter and available development examples. Verify that the generated project rebuilds from its saved sources in a clean copy without stale build outputs or original DEX fallback. Report deterministic, model-assisted, replayed and human-assisted outcomes separately.

Run .venv/bin/python -m pytest -q and the relevant integration checks. Save a concise handoff under runs/phase-09/<unique-run-id>/HANDOFF.md with changed files, commands, evidence paths, results, blockers and the next step. Report what you actually verified.
```

## Phase 10: Measure which changes improve complete rebuilds

**Prompt:**

```text
Work in the current ReDexter checkout. Inspect git status and the previous phase’s artifacts first. Preserve user changes and prior runs. Use fresh output directories, authorized inputs and sequential local builds. No local CPU inference, paid APIs or new cloud sessions. Use only an already authorized GPU session for live inference. Implement this phase only.

Build a reproducible comparison runner and report using the existing manifests and redexter/pipeline.py. Use development inputs only. Compare raw export, deterministic stabilization, individual rule groups disabled, Java-only repair, raw Smali repair, compact context and the autonomous strategy where supported. Reuse only verified common checkpoints. Keep inputs, model settings and budgets comparable, and explain any differences. Preserve all enrolled apps, including those blocked before inference. Show both end-to-end outcomes and results on eligible repair cases.

Generate per-app CSV or JSON and a readable Markdown summary from the same records. Include stage transitions, newly built apps, lost successes, functional discrepancies, tokens, wall time and intervention type. Test totals against hand-checked synthetic paired cases and the saved frozen evaluation. Do not infer model quality from mock runs. Choose defaults using the measured trade-offs, document unresolved regressions and prepare a versioned configuration for a fresh evaluation.

Run .venv/bin/python -m pytest -q and the relevant integration checks. Save a concise handoff under runs/phase-10/<unique-run-id>/HANDOFF.md with changed files, commands, evidence paths, results, blockers and the next step. Report what you actually verified.
```

## Phase 11: Validate a release on previously unseen applications

**Prompt:**

```text
Work in the current ReDexter checkout. Inspect git status and the previous phase’s artifacts first. Preserve user changes and prior runs. Use fresh output directories, authorized inputs and sequential local builds. No local CPU inference, paid APIs or new cloud sessions. Use only an already authorized GPU session for live inference. Implement this phase only.

Prepare a release candidate for ReDexter using the tested configuration. Before running it, record the exact revision and local changes, dependencies, selection criteria, budgets, baseline, metrics and exclusion rules. Keep all previously inspected apps and related app families in development. Prepare a separate manifest targeting 50 fresh authorized open-source apps across different sizes, languages and dependency profiles. Record package, version, provenance, license and hash. If fewer are available, state the actual coverage. Do not tune the implementation on this cohort or quietly replace failures.

Run the frozen baseline and candidate on available inputs in fresh directories. Verify successful builds from clean copies and run available functional scenarios on the dedicated emulator. Report paired gains, losses, pending cases, test coverage and limitations. Keep this evaluation immutable. Move any later fixes to a new development cycle. Verify the README quick start on Counter, document supported scope and known failures, and provide exact reproduction commands. Distinguish a tested release candidate from a partially evaluated one. Do not publish, push or tag anything automatically.

Run .venv/bin/python -m pytest -q and the relevant integration checks. Save a concise handoff under runs/phase-11/<unique-run-id>/HANDOFF.md with changed files, commands, evidence paths, results, blockers and the next step. Report what you actually verified.
```
