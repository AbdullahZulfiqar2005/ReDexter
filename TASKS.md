# ReDexter work queue

[Current evidence](PROGRESS.md) · [Evaluation plan](benchmarks/NEXT.md) · [Technical guide](docs/rsmali/README.md)

## Active milestone · Colab infrastructure

- [x] Implement manifest-driven intake, per-partition disassembly, method coverage, exact no-op checks, isolated edits, assembly, signing, re-disassembly, conditional emulator observations and checkpointed reports.
- [x] Generate a private one-cell notebook from the two verified owned inputs. Validate its contents and runner imports offline.
- [ ] Run the [Antigravity handoff](benchmarks/colab/ANTIGRAVITY.md) in Colab. Review all 13 rows and distinguish device blockers from build or edit failures.
- [ ] Resolve setup or benchmark defects with separate recorded retries before enrolling external apps.

## Next milestone · external pilot

1. [ ] Prepare a private manifest for five unrelated authorized apps. Freeze versions, permissions, hashes, one edit per app and expected behavior before compiler tuning. Document exclusions.
2. [ ] Validate the frozen pilot manifest and tool versions with the Colab runner. Keep one assembler worker and confirm the evidence schema.
3. [ ] Run the original, packaging-only, direct assembly, no-op and edited variants on isolated infrastructure. Include a deliberately wrong edit. Keep blocked and failed attempts in the report.
4. [ ] Rank failures by affected apps. Select the next compiler or packaging improvement from those results. Candidate compiler work includes wide register pairs and typed control-flow joins.
5. [ ] Freeze the revised implementation and evaluate a separate cohort of 25–50 unrelated authorized apps if the pilot supports expansion.

## Completed milestones

- [x] Byte-preserving parser, source maps, checked literal and operator edits, undo, preview and browser plan editor.
- [x] Directory and partition support, bounded ZIP transport and paired evidence verification.
- [x] Integer, string, reference, field, call and switch examples. Unsupported method bodies stay read-only.
- [x] [Field Trip](docs/rsmali/FIELD_TRIP.md) demonstrated three Android variants. Counter and Score remain offline regression fixtures.
- [x] [River Ferry](benchmarks/RESULTS.md) tested state, resources, a blocked long edit and a negative control. Its follow-up replay separated DEX layout variation from Smali changes.

## Agent handoff

> Read AGENTS.md, PROJECT.md, PROGRESS.md and benchmarks/NEXT.md. Start with the first unchecked milestone. Check what authorized inputs are available before reporting enrollment. Prepare the manifest format and offline validation with owned examples if inputs are unavailable. Preserve the frozen River Ferry protocol and baseline. Keep compiler changes separate from benchmark infrastructure. Run lightweight Python checks locally, record exact evidence and leave Android builds and device work on authorized hosted infrastructure.
