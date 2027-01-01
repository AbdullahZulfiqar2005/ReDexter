# Evaluation plan after the first external build trial

**[Phase 9 diagnosis](phase9/RESULTS.md)** · All 25 direct rebuilds matched the saved DEX hashes. Removed field initializers explain all 24 direct structural failures. The apostrophe fix recovered four blocked string edits in a separate trial. All four compiled target checks passed, all four strict checks failed and Android behavior remains untested.

**[Phase 8 protocol](phase8/README.md)** · [Antigravity instructions](phase8/ANTIGRAVITY.md). The complete rerun at `f2aaaa9` produced 21 verified signed edits across 25 enrolled apps. One passed strict comparison with all controls. Android behavior remains untested.

**Status** — [Android 11 results](phase6/RESULTS.md) · [Phase 7 replay](phase7/README.md). The six development scenarios passed under fresh signing. Preserve the strict Clean Timer failure. Freeze the editor and the interaction budget before enrolling new families.

## 1. Freeze each cohort before tuning

Select five independent projects with permission to analyze, rebuild and test. Prefer standalone APKs that work offline without personal accounts. Include different code shapes such as Java, Kotlin, resource-backed screens, persistence and multiple DEX partitions. Record excluded categories and reasons. Keep Field Trip, River Ferry, Counter and prior repair cohorts outside the new evaluation set.

Record one row per app in a private manifest. Include application ID, project family, version, provenance, authorization, APK SHA-256, SDK constraints, ABI, DEX partitions, tool versions, emulator image and compiler commit. Define one requested edit and exact before/after UI observations for each app. Use observable actions such as two taps and relaunch, including one unchanged feature. Record an expected failure for a deliberately wrong edit. Keep the expected observations outside the adapter.

Commit the protocol and input hashes before seeing RSmali output. Use a separate revision for harness repairs. Do not drop an enrolled app because its edit is unsupported. Preserve the original outcome if a retry changes the result.

## 2. Generalize the hosted runner

The current [River Ferry workflow](../.github/workflows/fare.yml) builds one known Java app. Its adapter and UI evaluator are fixture-specific. The Colab runner now implements configurable inputs, edits, UI observations, per-DEX processing and resource inventory. Verify the owned fixtures first. Keep private binaries and UI dumps on authorized private infrastructure. Public Actions artifacts are unsuitable for private inputs.

Record the original run, packaging-only rebuild, direct Smali rebuild, RSmali no-op and requested edit separately. Run one wrong-but-valid edit as a negative control. Use the same disposable device image, initial state and actions for every variant. Reset data between installs. Retain it across restarts within each scenario. Pin one assembler worker for the initial comparisons. Record every unexpected DEX difference, then compare disassembly and runtime independently.

## 3. Report denominators before percentages

| Question | Count |
|---|---|
| Can the original run? | Original scenarios passed / enrolled apps |
| Was text preserved? | Byte-identical no-op trees / enrolled apps, plus the conditional count among imports |
| How much can people read? | Readable methods / parsed methods per app, with import failures listed separately |
| Can the requested edit be expressed? | Validated requested edits / all requested edits |
| Can the app rebuild? | Verified signed outputs / enrolled apps, separately for each variant |
| Did it work? | Edited scenarios matching all expectations / requested scenarios |
| Can the evaluator detect errors? | Deliberately wrong results detected / negative controls attempted |

For each stage use passed, failed, blocked or not_run. Record the earliest failing stage and preserve logs privately. An unrun scenario contributes no success. Report exclusions, counts of ineligible originals and conditional rates alongside the full denominator. A successful no-op cannot count as a successful edit.

## 4. Decide what to implement

If packaging-only runs fail, resolve packaging before changing the compiler. If direct Smali succeeds but RSmali fails, inspect the text diff and mapping. If rebuilds work but targets are blocked, rank unsupported instruction families by affected apps and requested edits. The River Ferry fee makes 64-bit register pairs a candidate. Wait for broader evidence before making it the priority.

After pilot fixes, freeze a new compiler revision and use a separate untouched evaluation cohort. Keep related forks, versions and projects from the same family together. Report pilot and evaluation results separately. The long-term 90% goal must name a metric, population and denominator before it can be evaluated.
