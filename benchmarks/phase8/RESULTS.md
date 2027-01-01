# Phase 8 build comparison · 1 January 2027

The first run stopped producing useful results during app 16 after a broken pipe. Preserve its 16 inspections, 12 verified signed edits and zero strict passes separately. The following counts come from the complete 25-app rerun alone. The [scorer](trial.py) reproduced the saved counts against the pinned manifest and revision `f2aaaa9`. The archived JSON and CSV matched the separate copies. Exit code 1 reflects failed checks in a finished run.

| Endpoint | Apps |
|---|---:|
| Inspected and exported unchanged Smali byte for byte | 25/25 |
| Verified signed builds for packaging, direct Smali and no-op, each | 25/25 |
| Requested edit exported, signed and payload verified | 21/25 |
| Strict re-disassembly with all controls | 1/25 |
| Android runtime tested | 0/25 |

Direct and no-op DEX hash inventories agreed for all 25 apps. Both paths failed strict re-disassembly on the same 24 apps. Each of the 21 edited builds differed from its no-op DEX inventory. Twenty failed strict comparison. The four blocked edits reported unsupported `check-cast`, `invoke-super`, `sget-object` and `.catch` contexts. The separate wrong control built and failed strict comparison. Its behavioral detection remains untested.

The strict target was 23/25. Diagnose disassembly differences on the direct path first. Hash agreement between rebuild paths cannot establish equivalence to the original. All 25 UI plans assume launch and restart. Check these predictions on original apps before interpreting device results. Keep the [selection and scoring rules](README.md) frozen and record follow-ups separately.
