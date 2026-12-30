# RSmali checkpoint · 31 December 2026

The user extended the original assignment. Continue with the first unchecked task in TASKS.md. Preserve completed milestones. Check Git status before editing.

## Verified milestones

- 8889c6f added the single-file compiler, view, preview and undo. The historical baseline passed 181 tests in a clean clone.
- c0c2376 added partition-aware directory projects, exact verification and per-class reporting. Duplicate owners within a partition, stale maps and failed exports are covered.
- 3c044ec expanded the integer subset to 46 forms. Old source maps can fail closed if a previously opaque method becomes readable. Retain prior views and reimport the original in a fresh directory in that case.
- dc7e682 added the checked one-command paired experiment. Two independent output bundles compared byte for byte.
- bec81d9 added the standalone editor. A simulated JavaScript DOM exercised reset, undo, validation and file switching. Python tests replayed embedded edits. An actual browser download remains untested.
- The independent bounded Python observations matched 36 expectations. A wrong increment passed text validation but failed five observations. The lightweight suite passed 264 tests including 172 RSmali tests. Four Java-related tests were excluded.

## Reproduce

See README.md for offline commands, AGENTS.md for the regression suite and docs/rsmali/MORNING.md for the report. Local ignored artifacts include runs/paired-counter/editor.html, observations.json, control/ and edited/. Keep generated artifacts private. Android assembly, signing, emulator behavior and real APK coverage remain unmeasured. No paid compute was used.
