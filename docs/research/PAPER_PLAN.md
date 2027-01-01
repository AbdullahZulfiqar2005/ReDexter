# Paper plan · Reversible edits in partially understood Android bytecode

**[Phase 18 briefing](README.md)** · [Manuscript draft](MANUSCRIPT.md) · [Related work](LITERATURE_REVIEW.md) · [Proposed study](STUDY_DESIGN.md) · [Proposal](PROPOSAL.pdf)

**Working question** — When a compiler understands only part of a method, how often can a developer make a predefined change while preserving unrelated Smali and producing an APK that exhibits the intended behavior?

## Revise the opening draft

1. Explain the task on a small original example. Show Smali, the RSmali view, a requested edit, its byte ranges and the resulting instructions. Distinguish verified methods from projections and untouched fallback.
2. Describe the algorithm for extracting editable sites, checking types and widths, rejecting ambiguous edits and verifying the regenerated view. Explain how the direct Smali control helps attribute differences to the assembler.
3. Present the [25-app study](../../benchmarks/phase8/RESULTS.md), [diagnosis](../../benchmarks/phase9/RESULTS.md), [session comparison](../../benchmarks/phase13_3/README.md) and [five-app pilot](../../benchmarks/phase17/README.md) separately. Their selection rules, revisions, workloads and endpoints differ.
4. Report failures and threats to validity. A signed APK, textual equality, a working feature and an understandable view answer different questions. Count missing targets, rejected edits and tool failures separately.

## Before submission

- Review related work and compare the same task against direct Smali edits and at least one suitable prior tool. State which workflows accept the same inputs and outputs. Avoid a novelty claim until that review is complete.
- Freeze a fresh family-disjoint cohort, edit requests and expected observations before rendering. Include non-English labels, resource-only targets, integer behavior, larger partitions and apps with no eligible edit. Keep rejected cases in the denominator. Use a separate protocol for each claim.
- Test on disposable Android devices. Compare original, direct, no-op, correct and wrong edits. Check launch, a specific changed output, restart and an unchanged feature. Record exact-text divergence alongside behavior.
- If claiming readability, measure people completing matched tasks with Smali and RSmali. Counterbalance order and record time, correctness and errors. Ask a faculty mentor about study design and institutional review before recruiting.
- Publish only approved summaries, reproducible tooling and permitted fixtures. Report per-app outcomes, uncertainty and version identifiers. Keep private APKs, credentials, logs and raw user observations private.

A focused tool or experience paper can start with existing evidence. A broader claim about real-world success or developer comprehension needs the additional evaluation above.
