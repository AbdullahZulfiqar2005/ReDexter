# Phase 2 · First external build trial

31 December 2026 · [Enrollment and scenarios](README.md) · [Frozen inputs](protocol.json) · [Machine-readable outcome](results.json)

**Five exact exports, four strict rebuilds, zero requested edit builds.** All five originals were inspected. Each contains a single DEX. The private CPU runtime had no usable /dev/kvm. No APK was observed running. The wrong edit was blocked before assembly, so the UI evaluator was never challenged.

| App | Parsed methods | Readable | With an editable field | Exact no-op export | Strict rebuild | First requested edit blocker |
|---|---:|---:|---:|---|---|---|
| Heading Calculator | 54 | 3 | 2 | Pass | Pass | Source method name absent |
| Simple Chess Clock | 92 | 0 | 0 | Pass | Pass | Unsupported signature with long and boolean parameters |
| Clean Timer | 13,818 | 1,925 | 241 | Pass | Fail | Unsupported check-cast |
| Page | 48 | 4 | 0 | Pass | Pass | Unsupported boolean return |
| PhoneFoneFun | 54 | 4 | 0 | Pass | Pass | Unsupported check-cast |

An editable field means a rendered method exposes an editor control somewhere. It does not imply that the requested literal is available. Clean Timer supplies 13,818 of 14,066 methods, including bundled libraries. The pooled totals of 1,936 readable and 243 editable methods heavily reflect that one app.

## What survived

| Stage | Outcome |
|---|---|
| Input hashes, package inspection and original signature checks | 5/5 |
| Packaging-only builds with original DEX | 5/5 |
| Direct assembly signed and payload checked | 5/5 |
| Direct assembly disassembled back to intended text | 4/5 |
| RSmali no-op export with original Smali bytes | 5/5 |
| RSmali no-op signed and payload checked | 5/5 |
| RSmali no-op disassembled back to intended text | 4/5 |
| No-op DEX identical to direct assembly | 5/5 |
| No-op DEX identical to original APK | 0/5 |
| Requested edits built | 0/5, all blocked |
| Deliberately wrong edit built | 0/1, blocked |
| Device behavior and negative detection | Unmeasured |

The runner returned a nonzero exit because both Clean Timer arms failed the strict comparison. It completed all 26 records. Neither control was discarded. The private bundle contains the exact 20 APKs, including the two that failed comparison. No signing keys were exported.

## Follow-up observations

Re-disassembling the saved Clean Timer builds in Colab found eight changed files and no missing files in either arm. Fourteen field declarations omitted explicit defaults, nine false and five null. Other changed lines were blank. The two rebuilt DEX hashes match. Direct assembly alone reproduces the difference. Keep the strict failure until a separately defined comparison and device evidence can address behavior.

Heading Calculator contains the requested format string in a method named `a(I)Ljava/lang/String;` in the same class. This is a candidate for manual review. Source equivalence has not been established. The request and negative control kept their original target and both blocked. The other four target methods exist. The requested literal occurs once in each except PhoneFoneFun, where the empty string occurs three times. Relaxing the cast restriction alone would still leave that task ambiguous.

## Engineering decision

The most frequent first rejection in every app was unsupported signatures or modifiers. Among the five specific targets, signatures and casts tied at two each. Test a narrowly scoped string edit on an owned example where the full method remains read-only. Require a unique site, unchanged original bytes outside the literal, re-disassembly and a separate UI oracle. Keep ambiguous or unresolved targets blocked. There is no evidence here that a smarter model or wider integer support would resolve all five tasks.

## Evidence boundary

The [receipt checker](../../scripts/check_phase2.py) verified the private bundle against the protocol and compared APK hashes, DEX hashes and non-signature payload entries. Colab verified signatures and ran the assembler with one worker and API 28. JVM warnings truncated the initial tool banners. The follow-up recorded OpenJDK 21.0.13.1 and the installed package versions in [results.json](results.json). No emulator image was used. Same-cohort retries are development results. A future generalization claim requires separate untouched projects.
