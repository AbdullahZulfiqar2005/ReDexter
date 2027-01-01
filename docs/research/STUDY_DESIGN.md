# Phase 19 study design for discussion

**Status** — Proposed, unregistered and unrun. This is a companion to the [pilot rules](../../benchmarks/NEXT.md). The existing apps are development evidence. Reserve new families for confirmation.

## Choose one main claim

Can RSmali complete a requested change with a passing behavioral check and byte-for-byte preservation outside a predeclared region? The main comparison is direct Smali editing with a JADX reference view. Both workflows receive the same disassembled input, task, limits and device checks. For automated tasks freeze the exact rules and inputs in each arm. Compare human effort separately.

| Question | Unit | Report |
|---|---|---|
| RQ1. How often is the whole task completed? | One paired task per enrolled app family | Success count per arm, paired difference and discordant pairs |
| RQ2. Where do attempts fail? | All enrolled tasks and all controls | Selection, unsupported code, invalid export, assembly, signature, payload, structural mismatch, install, observation |
| RQ3. Does the view help developers? | Participant by task, in a later study | Correct completions within budget, time including timeouts, mistakes and prior experience |

## Freeze before looking at generated views

1. Start with five new authorized families for a feasibility run. Keep these outside the eventual confirmatory cohort. Draw from a pinned official index, record release hashes, license, provenance, exclusions, toolchain and independent upstream family. Check forks manually. Require an original runnable offline scenario with no private accounts. Keep a screening log even for ineligible packages.
2. Use the original UI and permitted source material to select the first deterministic label or arithmetic task in a predeclared scenario order. Include resource-backed and non-English labels. Record task type before seeing RSmali. A missing DEX representation is a measured coverage limitation. Use a separate positive-control sample for guaranteed DEX targets.
3. Independently specify original output, requested output, deliberately wrong output, an unchanged neighboring feature, restart action and permitted Smali byte ranges. Use semantic target identities when register layout differs. Freeze expected bytes separately from the implementation. Do not derive the oracle from generated maps.
4. Pin compiler, harness, tools, JVM, signing procedure, device image, CPU class, edit and execution budgets, retry policy and sample manifest in a private commit. Log the digest and timestamp. Use a fresh revision for harness repairs. Set a larger sample size using feasibility data and a minimum useful paired difference before opening new inputs.

## Required variants and checks

| Variant | Purpose |
|---|---|
| Original release | Verify the predicted baseline and unchanged feature. |
| Packaging-only copy with the test key | Isolate effects of packaging and signing identity. |
| Direct assembly with no edits | Measure assembler-induced drift. |
| RSmali no-op | Force recompilation and separately exercise the unchanged export shortcut. |
| Direct Smali edit with JADX available | Establish the strongest simple baseline. |
| RSmali requested edit | Measure the same change with the same APK packaging path. |
| Valid but incorrect change | Require the target check to reject it. Include at least one per task type. |

Reset device state between variants. Retain state through each restart. Record installation, launch, action, expected output, unchanged control and restart independently. Compare every DEX and non-signature payload entry. Archive private evidence separately and publish reviewed summaries only.

A family passes the main endpoint for an arm when the original and controls behave as predicted, the export changes only the authorized region, the signed APK passes payload and compiled-target checks, and the requested and unchanged behaviors survive restart. Report the stricter endpoint that also requires exact re-disassembly in a separate column. A wrong edit accepted by an oracle invalidates that endpoint until independently investigated. Preserve the first results. Never relabel a textual mismatch as a pass.

## Analysis and stopping rules

- Keep every enrolled family in the primary denominator. Show missing observations explicitly and report conditional rates as secondary. Separate task discovery from editing given a known target.
- Use a paired table of both passing, baseline alone, RSmali alone and neither passing. Report the absolute difference and a family-level paired confidence interval. For a confirmatory sample, preselect an exact McNemar test on discordant pairs if justified. Five cases are descriptive.
- Record wall time by stage, output size and cache status. Compare like scopes with randomized order, separate cold and warm conditions, and declared repetitions. Preserve failures and timeouts.
- If the feasibility group exposes no arithmetic opportunities, report this and treat an expanded grammar or arithmetic-enriched sample as a new experiment. If direct Smali matches the editor, report parity or uncertainty and test error prevention separately.

## Optional human evaluation

Consult the university about review requirements before recruiting. Use consenting participants, synthetic or licensed offline fixtures, anonymized records and withdrawal procedures. Balance prior Smali familiarity. Give matched training, alternate which tool appears first and avoid repeating the same answer for a participant. Use a fixed time budget, an independent answer checker, and a participant-level analysis accounting for repeated tasks. A reduction in lines or jumps alone supports no comprehension claim.
