# Phase 5 · Results on three previously blocked edits

31 December 2026 · [Registered targets](protocol.json) · [Machine-readable evidence](results.json) · [Reproduction and owned example](README.md)

**All three reviewed edits exported, assembled, signed and passed strict re-disassembly.** Each changed the selected string and preserved the other disassembled files. The deliberately wrong control also built. No Android UI observations were made.

| App | Selected location | Before → after | Files compared | Changed files |
|---|---|---|---:|---:|
| Heading Calculator | Formatter argument, line 203 | `%d` → `[%d]` | 23 | 1 |
| PhoneFoneFun | Display text after goodbye, line 733 | Empty → `Bye` | 17 | 1 |
| Signboard | Positive dialog button, line 1055 | `OK` → `Apply` | 35 | 1 |
| Heading Calculator, wrong control | Same formatter argument | `%d` → `x%d` | 23 | 1 |

## Evidence

The trial inspected three original APKs, parsed 212 methods in 75 classes, and retained all 16 records. The unmodified packaging, direct assembly and RSmali no-op controls passed for each app. All three no-op exports preserved exact Smali bytes and matched direct assembly at the DEX level. Colab verified signatures and payloads for 13 rebuilt variants. The private receipt also contains the three originals.

The compiler rechecked each selected source snapshot, line, nearby instructions, immediate call and argument. A separate check compared the signed direct and edited disassemblies without using the compiler's source map. In PhoneFoneFun, two other empty literals in the click handler stayed untouched. The control used the same Heading Calculator site as the intended edit with a deliberately different output. It remains untested whether the UI evaluator rejects it.

## What remains unknown

Colab had no usable /dev/kvm. Package and disassembly checks cannot establish launch, display text, state persistence or the absence of side effects. Test the exact saved artifacts on an isolated Android runtime. Verify the correct and wrong Heading Calculator screens separately, exercise keypad entry and hang-up, and check the Signboard dialog and persistence.

This trial deliberately targeted failures from [Phase 3](../phase3/RESULTS.md). Codex reviewed the [Phase 4 locations](../phase4/README.md) before freezing the follow-up. No unseen apps were enrolled. This result does not establish automatic target discovery accuracy, a population success rate or a Java-source rebuild. Clean Timer's earlier strict mismatch remains unresolved.
