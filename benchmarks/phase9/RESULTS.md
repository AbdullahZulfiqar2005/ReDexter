# Phase 9 · Why strict comparison failed

1 January 2027 · [Protocol and commands](README.md) · [Frozen Phase 8 results](../phase8/RESULTS.md)

**Four of four previously blocked string edits now build and pass the compiled target check.** Across two compiler versions there is a signed edited APK for every enrolled app. The Phase 8 rerun remains 21/25 signed edits and 1/25 strict passes with controls. The updated compiler has only been build-tested on the four retries. No Phase 9 device result is available.

## Independent direct rebuilds

The private Colab replication reproduced both saved direct and no-op DEX inventories for all 25 apps. One had identical disassembly. In the other 24, the only changes were 532 omitted field initializers in 248 Smali files. File paths and line counts matched. There were 321 removals of `false`, 205 of `null` and six of `0x0`. The same differences occur without the editor. This explains the strict failures on the controls. We did not independently reproduce the 21 original edited disassemblies or establish runtime equivalence.

The [aggregate](direct.json) retains the raw tool metadata comparison. The Java, apksigner and Smali banners in this VM began with container warnings and were truncated. A separate version query found the original version strings in all three complete outputs. Package versions matched. The aggregate reports tool metadata inequality as recorded.

## Targeted compiler follow-up

The old report displayed the first unsupported instruction in each method. The partial string scanner already tolerated those instructions. An escaped apostrophe in a Smali literal made it discard every editable string in that method. The new decoder reads the escape in pairs with neighboring backslashes, checks duplicates by decoded value and preserves original token spellings on unchanged export.

All four original class files passed unchanged byte checks and exact single-token changes. All four full APKs assembled, passed signature and payload verification, and failed strict comparison. Each contained the requested value exactly once in the selected method. Independent disassembly of each original and rebuilt target class matched byte for byte after substituting that one compiled string token. In one app baksmali escaped an apostrophe in the new token. This caused one extra spelling mismatch alongside the removed field initializers. The decoded value matched.

## What remains unknown

The archived APKs and reports remain private. The private CPU VM lacked KVM. All 25 predictions use launch and restart, even for methods associated with later interactions. The device checker must establish that the predicted screen appears on the original before awarding credit. Keep original scenarios, any revised actions and any future full-cohort build on one compiler revision separate. The 90% runtime goal remains unmeasured.
