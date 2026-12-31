# RSmali checkpoint · 31 December 2026

## Phase 1 · Colab handoff

Runner revision 78598d1. The private notebook is at runs/ReDexter-Phase1.ipynb in the shared workspace. Its cell compiles as Python, the embedded modules import without third-party dependencies, and both APK hashes match the manifest. The [Colab guide](benchmarks/colab/README.md) describes assumptions and report fields. Next run the [Antigravity prompt](benchmarks/colab/ANTIGRAVITY.md).

The offline regression suite passed 333 tests with four exclusions. Replaying stored fixture disassemblies yielded exact no-op bytes, four separate one-token exports including the negative control, and a blocked long fee. The new runner has not been executed in Colab. Its installation, build and emulator results are unmeasured. No external apps have been enrolled.

## River Ferry · latest verified checkpoint

| Reference | Evidence |
|---|---|
| Compiler `51e03d5` and fixture `7e75464` | Frozen independently of the first hosted run. |
| Harness `1d2c731` and [Android run](https://github.com/AbdullahZulfiqar2005/ReDexter/actions/runs/52939376866) | Four classes and nine methods. One readable method. One successful ticket edit, one blocked fee edit and a detected wrong price. |
| Diagnostic `00a21b4` and [assembly replay](https://github.com/AbdullahZulfiqar2005/ReDexter/actions/runs/52939972452) | The same input produced both DEX hashes. All twelve disassemblies matched. |
| [Results](benchmarks/RESULTS.md) and [JSON evidence](benchmarks/river-ferry-results.json) | 24 UI observations across six APKs. Local suite passed 314 tests with four exclusions. |

## Previous Field Trip result

The [Field Trip Android report](docs/rsmali/FIELD_TRIP.md) and [offline HTML](docs/rsmali/field-trip.html) supersede the earlier text-only checkpoint. Hosted run 52930328226 at 62d04a7 assembled, signed, disassembled and launched three APKs. The unedited DEX was byte-identical. Android showed Trail #1: 7 for both controls and Ridge #2: 15 after three edits. Local checks replayed the edits and audited 15 downloaded-source experiment files. The broader test suite passed 303 lightweight checks with four Java-related exclusions. No general APK success rate has been measured.

The current compiler covers 63 forms, including strings, method calls, object operations and switches. Source archives, fixture path handling and evidence verification are documented in docs/rsmali/README.md. Unsupported reference branches and exception handlers stay read-only. Old Counter maps require fresh import because title() now supports string edits.

## Historical milestones

- 8889c6f added the single-file compiler, view, preview and undo. The historical baseline passed 181 tests in a clean clone.
- c0c2376 added partition-aware directory projects, exact verification and per-class reporting. Duplicate owners within a partition, stale maps and failed exports are covered.
- 3c044ec expanded the integer subset to 46 forms. Old source maps can fail closed if a previously opaque method becomes readable. Retain prior views and reimport the original in a fresh directory in that case.
- dc7e682 added the checked one-command paired experiment. Two independent output bundles compared byte for byte.
- bec81d9 added the standalone editor. A simulated JavaScript DOM exercised reset, undo, validation and file switching. Python tests replayed embedded edits. An actual browser download remains untested.
- The independent bounded Python observations matched 36 expectations. A wrong increment passed text validation but failed five observations. The lightweight suite passed 264 tests including 172 RSmali tests. Four Java-related tests were excluded.

## Reproduce

Use the [quick start](README.md#try-it-offline), [lightweight test commands](AGENTS.md), [Field Trip instructions](docs/rsmali/FIELD_TRIP.md#reproduce) or [River Ferry guide](benchmarks/README.md#reproduce). Hosted artifacts expire. Saved reports remain available in the repository. Keep local generated results under the ignored runs/ directory.
