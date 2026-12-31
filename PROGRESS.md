# RSmali checkpoint · 31 December 2026

The user extended the original assignment. Continue with the first unchecked task in TASKS.md. Preserve completed milestones. Check Git status before editing.

## Current result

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

See README.md for offline commands, AGENTS.md for the regression suite and docs/rsmali/MORNING.md for the report. Local ignored artifacts include runs/paired-counter/editor.html, observations.json, control/ and edited/. Keep generated artifacts private. Android verification for Field Trip is documented above. Real-world coverage remains unmeasured.
