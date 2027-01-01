# Phase 13.2 · Separate inspection and incremental rebuilds

[Command guide](../../docs/rsmali/APK.md#choose-the-scope) · [Full rebuild baseline](../phase13/README.md)

## Private development checks

The input matched the prior 14-partition APK. The first inspection attempt timed out during worker launch. A retry completed on a fresh private CPU VM. The CLI now probes worker status after a lost launch acknowledgement. The following timings cover successful attempts only.

| Scope | Elapsed | Observation |
|---|---:|---|
| Inspect classes9.dex | 86.45 s | 65 classes, 409 methods, no export or rebuilt APK |
| Incremental project edit | 137.76 s | One uploaded view and one changed string, one assembled partition, 13 reused partitions |

The constructor greeting was read-only. A separate workspace copy supplied an editable prompt instead. The new prompt marker occurred exactly once in the rebuilt DEX and was absent from the original. The worker signed the APK and verified its payload. Re-disassembly matched the edited partition's expected Smali across all 65 classes. A local inventory check confirmed all other DEX hashes and 262 non-signature payload entries matched the input. No Android device or model was used. The earlier 16 full-build mismatches remain a separate result.

The incremental run spent 59.84 s installing tools and 27.00 s uploading the bundle. DEX assembly took 3.70 s. The 60-second end-to-end target remains open. This trial measures a small, selected partition and one indexed project edit. No whole-APK inspection timing or large-partition speedup is claimed.

## Verification boundaries

New projects include an index of generated view hashes tied to the input APK and manifest. The index selects files for upload. The worker checks each selected source hash against its own disassembly and recompiles against freshly generated views. All other classes in the affected partitions come from the input. The comparison covers every class in each assembled partition. Each remaining DEX is checked by hash. Older unindexed workspaces and global string replacement require wider discovery.

Keep editing the original inspection workspace. Incremental output may contain only a subset of the original project. Every build starts with the specified APK, so previous edits must be included to carry them forward.
