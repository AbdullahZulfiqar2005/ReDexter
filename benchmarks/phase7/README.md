# Phase 7 · Independent replay of device observations

Design the verifier before scoring. Bind each trial to the expected phase, package, variant and APK hash. Preserve the original ordered UI snapshots privately. Recompute expectations from observed widget text and identity independently of the Android driver. Treat absent screens and setup failures as unverified. Require all four controls and the edited case to pass before awarding app-level success. Report Android behavior separately from strict assembly. Require the wrong control to satisfy its own observation and fail the positive check. Reject missing, reordered, duplicated, altered or foreign records. Use synthetic corruptions to test these rules. Never count synthetic data as device observations.

## Replay a private run

Use an independently recorded SHA-256 of the downloaded evidence file. Preserve the original and each retry separately. Run this lightweight command at the repository root.

```sh
python3 -m benchmarks.phase7.replay runs/phase6/attempt1.json --sha256 "$EVIDENCE_SHA256"
```

The replay uses the application IDs, activities, APK hashes and variant names recorded in the existing Phase 3 and 5 reports. It expects the original group first, followed by requested, wrong, no-op, direct assembly and package variants. Acceptance depends on actual visible widget values. The Android test driver never provides a correctness flag. The verifier treats missing cases from partial checkpoints as not run. A blocked action is distinct from a fully observed screen with unexpected values. A finished run must include every record.

A UI pass requires the exact ordered observations for an individual arm. App-level behavior requires the requested edit plus four controls. A stricter column also requires the stored assembly comparisons to have passed. The deliberately wrong Heading Calculator arm must display x0 on both launches and fail the positive [0] expectation. It is excluded from the requested edit denominator.

The receipt digest protects against subsequent file changes when compared to a trusted record. It does not authenticate a compromised worker. This check shares the device's accessibility observations and cannot detect a misleading accessibility tree. No private APK, screen, key or raw UI log belongs in Git.

## Separately signed Android 11 comparison

The [manually dispatched workflow](../../.github/workflows/android-trial.yml) downloads only pinned public inputs. Each app has a fresh Android 11 worker. The rebuilt APKs get a new temporary signing key. For each arm, the worker compares a canonical hash of DEX and non-signature ZIP entry digests with [the recorded inventories](../phase6/payloads.json). Matching these digests does not establish APK byte identity. Package signatures, ZIP metadata, and sensitivity to re-signing remain separate concerns.

The Android driver records widget observations. The Phase 7 oracle evaluates them on the worker. Only per-arm statuses, frame counts, comparison flags and the evidence digest leave the worker. The raw evidence is discarded with the runner. An outside reader can check the summary and repeat the trial, but cannot replay those raw observations from the digest.

For a completed six-job run, save the workflow log privately and run the following command.

```sh
python3 -m benchmarks.phase7.aggregate runs/phase6/hosted.log
```

The aggregator checks that all six jobs and their 31 arms are represented exactly once. It distinguishes a scenario pass, a scenario pass with matching payloads, and a scenario pass with both matching payloads and successful strict re-disassembly. The deliberately wrong arm is reported separately. A successful infrastructure job alone earns no credit.
