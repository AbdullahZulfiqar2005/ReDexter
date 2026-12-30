# ReDexter work queue

- [x] Single-file Counter and Score fixtures, golden Counter view and source maps.
- [x] Constrained integer edits, conditional jumps, byte-preserving export, undo and offline preview.
- [x] Parser, edit and CLI regression suite with independent Counter arithmetic checks.
- [ ] **Next task** — Add directory import and export for owned Smali fixture trees. Preserve relative paths, all untouched bytes and DEX partitions. Test identical class descriptors under smali/ and smali_classes2/, a single edit in one partition, duplicate identities within a partition, stale maps, symlinks, a malformed file and failed export with no partial tree.
- [ ] Expand operand families one at a time with positive, negative and encoding-boundary checks.
- [ ] Prepare the cloud-only Android adapter and separate baseline, no-op and edited evidence. Follow PROJECT.md for subsequent phases.

## Antigravity handoff

> Read AGENTS.md, PROGRESS.md, PROJECT.md and docs/rsmali/README.md. Verify the offline baseline, then implement the directory task above. Keep single-file commands compatible. Work from fixture trees only. Run the lightweight tests and record exact counts, failed checks, commands and the next incomplete task. Leave Android builds and device tests for the isolated cloud stage. Never count a text round trip as a working APK.
