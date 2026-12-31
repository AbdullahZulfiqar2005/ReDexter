# River Ferry · first held-out benchmark

**One of two requested changes worked end to end.** The unedited app survived the round trip. The editor recognized one of nine methods across four classes. It preserved the other eight as read-only Smali. These are three distinct measurements on a single owned app.

[Benchmark protocol](fare/PROTOCOL.md) · [Machine-readable results](river-ferry-results.json) · [Android run](https://github.com/AbdullahZulfiqar2005/ReDexter/actions/runs/52939376866) · [Serialization replay](https://github.com/AbdullahZulfiqar2005/ReDexter/actions/runs/52939972452)

[Reproduction guide](README.md#reproduce) · [External pilot results](phase2/RESULTS.md)

## Android 11 emulator observations

The columns show credits displayed by the app. Each variant started with cleared data. Restart followed a force-stop with app data retained.

| Variant | Launch | Tap once | Tap twice | Restart | Outcome |
|---|---:|---:|---:|---:|---|
| Original | 2 | 5 | 8 | 8 | Baseline established |
| Repackaged original DEX | 2 | 5 | 8 | 8 | Passed |
| Direct Smali reassembly | 2 | 5 | 8 | 8 | Passed |
| RSmali no-op | 2 | 5 | 8 | 8 | Passed, exact Smali bytes |
| Ticket price 3 → 5 | 2 | 7 | 12 | 12 | Requested behavior passed |
| Dock fee 2 → 4 | — | — | — | — | Blocked at edit, no APK produced |
| Deliberately wrong ticket price 4 | 2 | 6 | 10 | 10 | Correctly rejected by the price-5 oracle |

All six produced APKs passed signing checks, installation, launch and restart. The compiled manifest and resources matched byte for byte across the six. The negative control's successful rejection is a harness check and does not count toward requested edits. The blocked fee edit is included in the denominator. A passing CI run means all controls worked and unexpected errors were absent.

## Why the fee was blocked

The Java compiler emitted a 32-bit integer constant for ticket()I. The adapter found one mapped literal and changed only 0x3 to 0x5. The separate dockFee()J returns a 64-bit long using const-wide/16 and return-wide. The frozen compiler has no supported mapping for that method. ReDexter retained it during the ticket edit and refused to modify it during the fee request.

The original, intended change and deliberately wrong change all launched at 2 credits. A launch-only check would have missed the wrong result. The UI evaluator checked resource text and action results, and the local verifier reread 24 UI dumps. Additional local tamper checks rejected a changed UI observation, an altered APK and a changed disassembly.

## What the DEX mismatch means

Direct assembly and no-op assembly produced different DEX bytes. The verifier initially flagged this discrepancy. The exact comparison is still recorded as false. Comparing the two files showed changes in annotation ordering and offsets, alongside the DEX header checksum and signature.

A follow-up diagnostic used the original disassembly as a fixed input, with no editor in the loop. Six single-worker assemblies all yielded the no-op hash. Six four-worker assemblies produced the direct hash three times and the no-op hash three times. All twelve disassembled to the same files. Both original test hashes were thus reproduced without changing any source. Future comparisons should record exact hashes, disassembly and runtime separately and pin the assembler worker count for reproducibility.

## Scope

The compiler was frozen at 51e03d5, the fixture and expected outcomes at 7e75464, and the first Android job ran at 1d2c731. The follow-up diagnostic ran at 00a21b4. No compiler tuning occurred between them. The fixture was deliberately small and includes a known challenging type. The results do not estimate compatibility across Android apps. This test copied binary resources from the original APK. It did not reconstruct arbitrary resource projects or test release signing, native components, split packages or real-device behavior.
