# Independent RSmali benchmark

[Phase 17 pilot](phase17/README.md) · [Phase 18 research briefing](../docs/research/README.md) · [Proposed next comparison](../docs/research/STUDY_DESIGN.md)

**Phases 6 and 7** — [Android results](phase6/RESULTS.md) · [Evidence checker](phase7/README.md). All six selected edits passed their Android 11 UI scenarios using fresh signatures and matching DEX and resource contents. Five also passed strict re-disassembly. These apps were used during development.

[Measured results](RESULTS.md) · [JSON evidence](river-ferry-results.json) · [Next evaluation](NEXT.md)

River Ferry is the first **held-out fixture for the frozen compiler**. It is an owned Java app compiled on a GitHub-hosted worker. The source, edit requests and UI oracle were committed before the first run. [Protocol](fare/PROTOCOL.md) · [Oracle](fare/protocol.json) · [Hosted workflow](../.github/workflows/fare.yml)

The test separates preservation, editability and behavior. There is one app, two independent edit requests and a deliberate wrong edit. Rebuilding an unchanged app is not a successful edit. A blocked request stays in the edit denominator. A failed build or missing device run cannot count as a successful negative control.

## What each comparison isolates

| Variant | Difference from the original | Useful comparison |
|---|---|---|
| original | Java source, compiled resources and D8 output | Establish behavior and resource labels |
| package | Repackage extracted DEX and compiled payload without disassembly | Isolate packaging, alignment and signing |
| smali | Direct Baksmali disassembly and Smali assembly | Separate assembler effects from the editor |
| noop | Import and export all Smali without edits, then assemble | Compare source bytes and DEX with direct reassembly |
| ticket | Raise the integer fare from 3 to 5 | Test a requested change through two taps and restart |
| fee | Raise a separate long-valued fee from 2 to 4 | Measure whether a less common type can actually be edited |
| negative | Raise the fare to 4, but test against the requested fare of 5 | Prove a valid, running APK can fail the intended behavior |

The UI evaluator uses the app package, resource-backed title, button text and visible total. It taps the button using its current bounds. Each install is cleared before first launch. The app is force-stopped after the second tap and relaunched without clearing its data. No expected totals enter the edit adapter. It receives only the class descriptor, target method and old and new literal values.

## What preservation means

A well-delimited unsupported method can stay read-only while another method changes. A malformed file can still prevent import. Unsupported code may also depend on an edited value. The assembler, Android verifier, resources, native components and signing requirements impose separate constraints. Always test the original first, then packaging, direct assembly, no-op and edited outcomes. A no-op result alone does not establish that a requested edit is possible.

## Reproduce

Use the recorded harness revision on hosted infrastructure. The workflow checks that redexter/ and benchmarks/fare/ match their frozen revisions. For a future compiler, register a new comparison instead of silently updating the old baseline. Only the owned fixture is uploaded.

```sh
gh workflow run fare.yml --ref main
gh run list --workflow fare.yml --limit 3
```

The following example verifies the recorded run and its matching [diagnostic replay](../.github/workflows/fare-replay.yml). Use fresh download directories. The worker retains the APKs and UI dumps for seven days. No signing key is uploaded. After expiry, the committed JSON retains the reported observations and hashes, but a complete replay requires new artifacts.

```sh
RUN=52939376866
gh run download "$RUN" -n river-ferry -D "runs/fare-$RUN"
gh run download 52939972452 -n replay -D runs/fare-replay
python3 -m benchmarks.verify "runs/fare-$RUN" --run "$RUN" --replay runs/fare-replay
```

The replay shown above belongs to the first run only. For a new run with identical direct and no-op DEX files, omit the replay option. If their hashes differ, create a separate diagnostic workflow with its download step pinned to the new run ID. Supply that run’s matching replay directory. Verification requires identical disassembly and reproduction of both recorded hashes. If either check fails, report the discrepancy as unresolved. The diagnostic checks both disassembly equality and repeated serialization of the same input. Its current configuration targets the original run.

The verifier reopens each downloaded APK and compares its SHA-256, DEX, compiled resource and manifest bytes to the records. It reads every UI dump again and checks observed totals. It requires both the expected blocked/attempted stage information and working controls. Signature validation itself is performed by apksigner on the worker. The verifier shares the UI reader and comparison function with the hosted test, so it checks evidence consistency rather than providing a second implementation of the UI oracle.

## Limits

This is a reproducible engineering benchmark, not an external blind study. The authors chose the small Java fixture and know the unsupported type. The app is single-DEX, uses a disposable signing key and has no native dependencies. The workflow copies compiled resources and the binary manifest from the input APK. Resource recompilation, splits, production signatures and third-party app compatibility are unmeasured. SDK and package versions can change with the hosted image. Keep separate denominators for apps, requested edits, method coverage and observed scenarios.
