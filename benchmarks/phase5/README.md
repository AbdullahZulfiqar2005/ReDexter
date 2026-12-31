# Phase 5 · Reviewed string edits

## Registered follow-up

Use the three pinned original APKs and the [reviewed locations](protocol.json) from [Phase 4](../phase4/README.md). Keep the old method names in the protocol. Preserve all previous results. This is a developer-reviewed retry on known failures. The review was performed by Codex using the saved disassembly and the previously defined tasks.

| App | Reviewed consumer and zero-based argument | Expected effect |
|---|---|---|
| Heading Calculator | String.format argument 1 | 0 becomes [0]. A separate wrong control should show x0. |
| PhoneFoneFun | TextView.setText argument 0 after the goodbye action | Hang-up changes the display to Bye. Other empty strings must remain unchanged. |
| Signboard | Dialog builder setPositiveButton argument 0 | OK becomes Apply. Cancel stays unchanged. |

Require the original candidate ID, file hash, line, partition and context hash. The exact literal must feed the specified call immediately in one unambiguous location within the method. Do not search for an alternative on failure. Count all requested edits, retain the negative separately and compare the edited and direct disassemblies. Report export, assembly, signature, strict comparison and device observation independently.
