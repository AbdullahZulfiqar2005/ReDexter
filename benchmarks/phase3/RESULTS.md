# Phase 3 · Partial string editing

31 December 2026 · [Registered tasks](protocol.json) · [Reproduction](README.md) · [Results JSON](results.json) · [Example preview](preview.html)

**Two of the five original requested edits passed strict build verification, up from zero.** Three exported exactly one token and produced signed APKs. The additional Signboard task was blocked. These results measure build behavior on selected apps. None of the APKs ran on Android in this experiment.

| App | Methods | Fully readable | Editable before | Editable now | Requested edit |
|---|---:|---:|---:|---:|---|
| Heading Calculator | 54 | 3 | 2 | 17 | Missing method. Wrong control also blocked. |
| Simple Chess Clock | 92 | 0 | 0 | 9 | Format string changed. Strict pass. |
| Clean Timer | 13,818 | 1,925 | 241 | 1,250 | Go! became Solve! Signed. Strict comparison failed. |
| Page | 48 | 4 | 0 | 9 | Empty editor default became Draft. Strict pass. |
| PhoneFoneFun | 54 | 4 | 0 | 5 | Three empty literals in the target. No unique editable match. |
| Signboard, new | 104 | 2 | Unmeasured | 31 | Expected showEditDialog method absent in the compiled activity. |

The original five projects now expose 1,290 methods with at least one editing control, up from 243. The fully readable total stays at 1,936 of 14,066. Clean Timer contributes 1,009 of 1,047 newly editable methods. These totals include libraries and do not measure how many tasks a user can accomplish.

## What the controls establish

- All six apps imported and exported identical untouched Smali. All six no-op APKs had the same DEX bytes as their respective direct assemblies. Five passed strict re-disassembly.
- The three signed edit builds passed payload verification. Each changed one quoted operand. A separate comparison disassembled the signed direct and edited builds without using RSmali maps. All other files matched, and only the planned literal differed in the target method. This covered 22 files for Chess Clock, 1,677 for Clean Timer and 16 for Page.
- Clean Timer failed the original-to-rebuilt text comparison for direct assembly, no-op and edit. Its edited APK differs from its direct build only by the requested change. This isolates the edit but does not waive the strict failure. See the [earlier field analysis](../phase2/RESULTS.md).
- The Signboard activity existed. The declared method and an exact OK constant were absent from that activity in follow-up disassembly. An exact OK constant occurred in one other class. That is a search lead only. No replacement target was chosen.
- The owned Label example passed the text audit. The unrelated Signboard result remains a separate 0/1. No transfer rate can be estimated from one task.

## Evidence and limits

The private CPU job used compiler revision a47804c and retained all 31 rows. The verified bundle contains six originals and 21 signed rebuilds. No device observations were recorded because the runtime lacked usable /dev/kvm. Three original pilot scenarios and Signboard also need additional UI actions. The negative control never built. The build checks establish neither UI correctness nor equivalence of behavior. The next test should exercise exact saved outputs and an owned wrong-but-buildable control on an isolated Android runtime.
