# RSmali checkpoint · 31 December 2026

**Overnight milestone complete.** Implementation commit `8889c6f` passed clean-clone verification. The 04:30 recovery check should skip completed work when the documentation and implementation are on origin/main.

- Added redexter/rsmali/, the shared CLI entry, fixtures/rsmali/, tests/rsmali/ and the [compiler guide](docs/rsmali/README.md).
- Run `python3 -m redexter.rsmali demo`. The clean-clone output matched [the transcript](docs/rsmali/demo.txt). The saved project workflow also passed a byte comparison and a two-token diff check.
- [AGENTS.md](AGENTS.md) contains the offline commands. RSmali passed 89 tests. The combined lightweight suite passed 181 with four Java-related exclusions and zero failures.
- The local ignored runs/rsmali-demo/ directory contains the project, noop/ and edited/ exports and counter.html. The repository contains reproducible inputs and instructions.
- [Morning report](docs/rsmali/MORNING.md) covers scope and limitations. Single-file only. No Android builds, device observations or real-app coverage figures.
- Next task for a separate milestone is partition-aware directory handling. See [TASKS.md](TASKS.md).

## Extended overnight work

The user requested additional implementation. Earlier single-file completion only applies to the original milestone. Continue with the next unchecked item in TASKS.md. Directory projects, verify and report passed 110 RSmali tests, including duplicate descriptors, missing files, a simulated full disk and isolated undo.

The integer subset now includes 46 forms. All 153 RSmali tests passed including the encoding matrix. When opening projects made by an earlier parser, source-map drift is intentionally rejected. Retain the old views and import the original into a fresh directory if a previously opaque method becomes readable.

The one-command experiment is implemented. Two complete output bundles compared byte for byte. Combined lightweight suite passed 259 tests with four excluded. See docs/rsmali/README.md for the command. Local evidence is under runs/paired-counter/.

## Offline editor checkpoint

The local runs/paired-counter/editor.html opens the two-file example with the two checked edits. Regenerate it using the compiler guide. The 261-test offline suite passed with four exclusions. A simulated JavaScript DOM checked reset, undo, validation and file switching. The actual browser download was not exercised. Python tests replayed the embedded edit data through the compiler with identical evidence. Keep the remaining queued tasks scoped to owned offline fixtures.
