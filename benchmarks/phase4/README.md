# Phase 4 · String target discovery

## Protocol before execution

Use the original [Phase 3 pins](../phase3/protocol.json) without editing their tasks. Scan the three blocked apps and one known positive control, Chess Clock. These are development regressions informed by earlier diagnostics. No accuracy estimate or new APK build is intended.

- Heading Calculator should surface the format string in the same class under a different method name.
- Signboard should surface the exact OK constant outside the expected activity.
- PhoneFoneFun should report the three empty literals in the expected method and block all three.
- Chess Clock should recover the expected unique format string in the expected method.

Report the partition, class, method, source line, neighboring instructions, scope of the match and eligibility for human review. Do not guess equivalence or change a target automatically. Preserve all earlier failures. Test actual plan creation and export on owned source only. Keep disassembly and raw context private.
