# ReDexter research briefing · Phase 18

**Decision for the morning** — Start drafting a focused paper on checked edits to partially understood Smali. Keep the current Android compiler as a baseline. Defer Unity and Flutter. Ask a supervisor to challenge the proposed comparison before collecting new data.

## Reading order

| Time | Document | Decision |
|---|---|---|
| 3 min | [Two-page proposal](PROPOSAL.pdf) | Can you explain the question without claiming full source recovery? |
| 5 min | [Opening manuscript draft](MANUSCRIPT.md) | Which observations belong in the paper? |
| 10 min | [Literature and competitors](LITERATURE_REVIEW.md) · [BibTeX](references.bib) | What remains open after apkSpy, DexPatcher, Soot and source-preserving transformations? |
| 7 min | [Proposed study](STUDY_DESIGN.md) | What outcome would show the editor adds value? |
| 5 min | [Supervisor meeting kit](MEETING.md) | Pick a discussion date and demonstrate one checked change. |

**Seedhi baat** — APK dobara ban jana aur sahi tabdeeli ke baad app ka theek chalna do alag sawal hain. Paanch apps dobara ban gayin. Sirf aik mein hamaray pehle se tay shuda rule ko munasib string mili. Baqi chaar mein edit ki koshish tak baat nahi pohanchi. Ab professor se yeh discuss karo ke Smali ke muqable mein RSmali ka faida kaise naapna hai.

## Read the evidence by question

| Question | Answer and source |
|---|---|
| Can the original text survive? | [Phase 10](../../benchmarks/phase10/RESULTS.md) preserved the unchanged Smali of one 24,530-class APK. [Phase 17](../../benchmarks/phase17/README.md) replicated exact exports on five small apps. |
| Can edits reach a signed APK? | [Phase 8](../../benchmarks/phase8/RESULTS.md) produced 21 signed requests from 25 apps. [Phase 9](../../benchmarks/phase9/RESULTS.md) recovered four blocked cases on a different revision. |
| Why did strict checks fail? | The Phase 9 direct rebuild control isolated omitted field initializers even without RSmali. Strict failures remain failures. |
| Has any device behavior been checked? | [Phase 6](../../benchmarks/phase6/RESULTS.md) exercised six selected development scenarios on Android 11. The five Phase 17 apps have no device observations. |
| Is it quicker? | [One timing study](../../benchmarks/phase13_3/README.md) measured small edits on a cached partition. Two of the final three runs finished under 30 seconds. |
| Is it easier for humans? | Unknown. Projected method counts and shorter output measure representation. A controlled comparison would measure developer performance. |

## Architecture

![Original Smali and its mapped view feed a checked compiler. Rejected edits stop. Accepted edits proceed to assembly and verification. Device tests are separate.](architecture.svg)

[Implementation guide](../../PROJECT.md) · [Historical notes](RESEARCH_NOTES.md) · [Paper checklist](PAPER_PLAN.md) · [Next tasks](../../TASKS.md)

The proposal is generated from [Typst](proposal.typ) and the diagram from [Graphviz](architecture.dot). From this directory, run `dot -Tsvg architecture.dot -o architecture.svg` followed by `typst compile proposal.typ PROPOSAL.pdf`. Inspect the page count and diagram after font changes.
