# Phases 16 and 17 · Expression editing and five-app build pilot

[Protocol](PROTOCOL.md) · [Compiler example](../../docs/rsmali/README.md#phase-16--editing-arithmetic-in-a-verified-method) · [Runner](trial.py) · [Independent file checks](audit.py) · [Scoring](score.py)

On 2 January 2027, five small F-Droid APKs from distinct upstream projects were tested on private CPU Colab. Their package IDs were absent from the previously checked manifests. This convenience sample used the local F-Droid index and checked downloaded hashes, package IDs and APK signatures. This was a static comparison. No APK was launched.

## Corrected build comparison

| Case | Classes | Exact untouched export | Direct strict | No-op strict | Requested edit |
|---|---:|---|---|---|---|
| A | 8 | Pass | Pass | Pass | No target |
| B | 20 | Pass | Pass | Pass | No target |
| C | 112 | Pass | Pass | Pass | Pass |
| D | 126 | Pass | Pass | Pass | No target |
| E | 3 | Pass | Pass | Pass | No target |

All five original Smali trees survived explicit view recompilation and byte comparison. All ten direct and no-op builds passed assembly, signing, payload verification and strict re-disassembly. The sole requested edit passed exact target and whole-tree checks. Its wrong-edit control also built and was correctly rejected by the requested-target check. A separate checker repeated signature verification, compared ZIP payloads and assembled DEX bytes, and checked the saved disassembly against expected source bytes.

**Primary result — 1/5** passed all controls and the requested edit. Only 1/5 had a target under the frozen English-like multiword string rule. Four apps never reached edit compilation. No target substitution was allowed. Single words, non-ASCII text, resource strings and code outside the package namespace can be missed. These outcomes cannot establish visible changes, usability or an internet-wide success rate.

## Representation and Phase 16 reach

Across 269 classes including libraries, 902 methods comprised 56 verified, 809 projected, 32 mixed, 5 declarations and 0 entirely raw. A projection can display instructions without permitting structural edits. These counts do not measure human comprehension.

On an owned arithmetic fixture, the compiler changed a register expression to a literal multiplication and inserted an addition. Colab assembled the resulting DEX and independently disassembled the expected three-instruction body including the return. This tests encoding, without runtime execution.

An exploratory [census](census.py) found **0 eligible Phase 16 methods among 120 methods under matching application package paths**. One APK had no matching classes under that heuristic. This count cannot distinguish obfuscation from package layout. The string trial provides no evidence for real-app arithmetic editing. A separate preregistered workload should test arithmetic changes in instance and projected methods and compare against direct Smali edits.

## Provenance and recovery

The first private freeze was `15d219b5e002c3e8e0a562934fe695cc8d361c06`. The no-op export and assembly paths collided in the runner. All five no-op builds stopped with FileExistsError. The first attempt scored 0/5 with five exact exports, five direct strict passes and one compiled target. Keep it separate.

Private revision `dd3e0db2713fb7907dd4237ef9dfaccad7ab3c74` changed only the no-op path and run root. A lost launch connection left no run directory. A detached launch completed the corrected comparison above using the same compiler, APKs, rules and order. The private manifest SHA-256 was `ffad917868ef129772895bc37bb54d02557802fe6698c50fcea1643e4ca20e22`. The VM was terminated after review.

For an authorized repeat, use a fresh private Colab CPU VM with Drive unmounted and Android tools installed. Stage the frozen Python modules, trial.py, owned Counter.smali and private apps.json under /content/p17b with matching numbered 0.apk through 4.apk. Run trial.py from that directory and then audit.py. Keep both reports private. Run `python3 benchmarks/phase17/score.py results.json audit.json` on the paired reports. Use a new freeze for changed inputs.
