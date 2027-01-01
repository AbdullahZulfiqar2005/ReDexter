# Phase 13 · Full APK performance comparison

## Scope

Two private CPU Colab runs used the same APK with 14 DEX partitions, 42,410 classes and 227,850 methods. Neither requested an edit. Each run regenerated the workspace, assembled every partition, signed a new APK, verified the payload, disassembled the result and delivered the full workspace. The runs used separate disposable machines. One pair of measurements cannot establish a general speedup.

| Elapsed seconds | Phase 12 | Phase 13 |
|---|---:|---:|
| Generate views and byte maps | 492.81 | 412.61 |
| Validate manifest | 79.94 | 9.25 |
| Compile views and write Smali | 829.17 | 42.13 |
| Verify exported files | 14.34 | 13.73 |
| Assemble DEX | 202.57 | 212.15 |
| Download and verify ZIP | 132.37 | 134.31 |
| Extract and verify workspace | 48.78 | 44.69 |
| **Total including all stages** | **2161.83** | **1309.35** |

The complete run saved 852.48 seconds (39.4%). The export stage saved 787.04 seconds. Generation is now the longest worker stage. Its detailed substage seconds sum across two processes and overlap in wall time. Use the parent stage for comparisons.

## What changed

The APK worker records view and map hashes in memory during verified writes. It reuses its own freshly generated manifest. Unchanged classes pass view, map and original hash checks before their original bytes are exported. Changed classes still undergo mapping, compilation and reparse checks. A separate pass compares every unchanged export with its source. Saved projects loaded from disk do not supply trusted hashes. Large jobs generate ordered batches using up to two processes.

The separate string replacement optimization scans verified inputs for decoded candidates before parsing candidate classes. This path was tested locally and does not contribute to the measured no-edit speedup.

## Correctness and limits

Both signatures and payloads verified. Each downloaded APK matched its own recorded digest. The two runs had identical rebuilt DEX hashes for all 14 partitions, project manifests, method categories, mismatch lists and empty edit diffs. Strict comparison still failed in both runs because re-disassembly omitted 21 false initializers and one zero in 16 files. Android runtime behavior was untested. No edited large-APK timing is claimed.

Run the [comparison](compare.py) with two private output folders.

```sh
python3 benchmarks/phase13/compare.py runs/home-serve-phase12 runs/home-serve-phase13
```

Next, profile rendering on a fixed sample and measure an independently verified one-edit run. Even eliminating generation entirely would leave about 15 minutes on this full workflow. Faster iteration will also require reducing transfer volume and repeated DEX work. Preserve the full comparison as a separate control.
