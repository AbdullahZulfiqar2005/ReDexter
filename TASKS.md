# ReDexter work queue

- [x] Single-file Counter and Score fixtures, golden Counter view and source maps.
- [x] Constrained integer edits, conditional jumps, byte-preserving export, undo and offline preview.
- [x] Parser, edit and CLI regression suite with independent Counter arithmetic checks.
- [x] Add directory import and export for owned Smali fixture trees. Preserve relative paths, all untouched bytes and DEX partitions. Test identical class descriptors under smali/ and smali_classes2/, a single edit in one partition, duplicate identities within a partition, stale maps, symlinks, a malformed file and failed export with no partial tree.
- [x] Extend narrow arithmetic and branch encodings to 46 forms, including boundaries and rejected edits.
- [x] Package the offline control and edited runs with a checked plan and evidence.
- [x] Build a no-install offline editor for owned .rsm projects. Allow selecting a file, searching methods and changing only mapped fields. Keep the Python compiler authoritative. Test escaped untrusted content, invalid edits, undo and reproducibility. Do not start a network service.
- [ ] Add a separate owned string-return fixture and strict escaped string support with conservative fallback. Test comments inside strings, exact no-op bytes, unsupported escapes, unicode and invalid changes. Keep prior workspace compatibility explicit.
- [x] Add independent bounded execution checks for owned integer fixtures with branches, loops, overflow, signed comparisons, a step cap and a deliberately wrong change. Label these Python checks separately from Android observations.
- [ ] Add an independent evidence checker. Recompute bundle inventories, plan hashes and diffs on disk, reject missing or extra files and distinguish expected edited behavior from accidental drift. Test tampering and truncated evidence with offline fixtures.
- [ ] Prepare a reproducible cloud-only Android verification job for the owned Counter fixture, with separate control, no-op and edited outputs. Test only command construction, preconditions and evidence handling locally. Keep real compilation, downloads, signing and execution off this laptop. Mark unrun stages explicitly. Follow PROJECT.md for subsequent phases.

## Antigravity handoff

> Read AGENTS.md, PROGRESS.md, PROJECT.md and docs/rsmali/README.md. Verify the offline baseline, then implement the next unchecked task above. Keep single-file commands compatible. Work from fixture trees only. Run the lightweight tests and record exact counts, failed checks, commands and the next incomplete task. Leave Android builds and device tests for the isolated cloud stage. Never count a text round trip as a working APK.
