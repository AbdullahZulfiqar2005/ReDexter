# Phase 1 · private Colab benchmark

**Status** — The [first Colab build run](../../PROGRESS.md) finished with two exact no-op exports, three successful requested edit builds and one blocked edit. The runtime lacked usable /dev/kvm. The two original fixture APKs have known hashes and earlier Android observations. Those prior observations cannot be counted as results of this runner.

[Antigravity instructions](ANTIGRAVITY.md) · [Owned manifest](owned.json) · [External pilot and launcher](../phase2/README.md) · [Pilot results](../phase2/RESULTS.md) · [Phase 3 follow-up](../phase3/README.md)

## Start with the owned smoke test

The shared workspace contains `runs/ReDexter-Phase1.ipynb`. It embeds a small source snapshot, the manifest and the two original APKs. The notebook is deliberately excluded from Git. No credentials, signing keys, private reports or model weights are needed. Keep the notebook private.

Upload the notebook to a fresh private Google Colab CPU runtime with no Drive mount or secrets. Run its only code cell. It creates a new temporary directory under /content, validates the transfer digest, installs the Android tools in that VM and requests a download of reports.zip. No GPU or model is required. The current shell command inside the notebook is equivalent to the following command from the extracted workspace.

```sh
python3 -u -m benchmarks.colab inputs/manifest.json --setup --out results
```

The bootstrap uses the runtime's package manager for OpenJDK 17, libsmali-java, aapt, zipalign and apksigner. An unavailable dependency or package installation failure is a setup error. The Python entry point checks for a Colab environment and refuses local builds.

Save the returned archive in a new folder under `runs/phase1/`. The runner updates it after each variant. A disconnected runtime can lose local files. If the download does not start, use the printed run directory and download `results/reports.zip` from the Colab file browser. A rerun creates a new experiment. There is no automatic cross-runtime resume.

## Expected scope, never assumed results

Each app gets four controls. The original is inspected and can be launched as supplied. The package-only variant reuses the input DEX. The direct Smali variant bypasses RSmali. The no-op variant compares every source file and directory against the original disassembly. Each additional variant requests one mapped literal change from the same original. The runner verifies the exported bytes and compares disassembly again after packaging.

| App | Baseline | Independent requests | Negative control |
|---|---|---|---|
| Field Trip | Trail #1: 7 | Title only should give Ridge #2: 7. Starting points only should give Trail #1: 12. | None |
| River Ferry | 2, 5, 8, 8 | Ticket should give 2, 7, 12, 12. The 64-bit fee is expected to block. | A wrong ticket should give 2, 6, 10, 10 and fail the ticket oracle. |

There are 13 variants, including the two originals, four requested edits and one negative control. The earlier Field Trip walkthrough combined three changes. This test isolates two of them. A blocked request stays in the edit denominator. If device checks are unavailable, no behavior success is credited. Do not infer an overall compatibility rate from these two known apps.

## Reports and device limits

- `report.json` records the revision, manifest digest, tool versions, hashes, coverage by partition, unsupported reasons, token changes, failures, and per-step UI match flags and XML hashes when available. `summary.csv` gives one line per variant. Both are in reports.zip. Treat text fragments and diagnostic messages as private.
- `finished` means the batch ended. Inspect each variant. `build_only` means the original was inspected or the rebuilt APK passed its applicable build checks without a device result. `blocked` is an unmet precondition or unsupported request. `failed` is an execution or verification failure. `not_run` has no observation. A nonzero exit can still produce a useful partial report.
- The runner checks for usable /dev/kvm and an existing Android SDK manager. An available, licensed SDK can provision a disposable API 30 x86_64 emulator. It uses only the new test AVD and removes each installed app after its scenario. Missing virtualization, SDK, accepted licenses or a successful boot leaves a recorded device blocker. No fallback to the owner's computer or any external service occurs. Use `--no-device` for an intentional build-only batch.
- Default cleanup keeps signed test APKs, logs and any UI XML in the temporary runtime. Use `--retain` for intermediate Smali and RSmali projects when storage permits. Nothing automatically uploads APKs, logs or XML. The temporary signing key is discarded after the batch.

## Prepare an authorized cohort later

The notebook generator is scoped to the two known files. For an external pilot, use the same CLI from a clean checkout inside Colab with a private input directory. Set REDEXTER_REVISION to the checkout's full commit ID. Review authorization before staging any APK. Freeze the private manifest and expected observations before reading compiler output.

Use [owned.json](owned.json) as the schema example. Each entry requires a unique lowercase ID, simple APK filename beside the manifest, SHA-256, package name, version, project family, provenance and authorization. The runner checks the hash and package. Other enrollment metadata is declared by the operator. Each optional edit names a DEX, a full method descriptor and a unique old and new literal of the same type. The current adapter supports integers and strings. The compiler controls writable spans. An ambiguous match blocks the edit. A negative control names its positive target with negative_for.

Supply a launch activity, steps and exact required visible text for each step. Supported actions are launch, tapping a uniquely labeled clickable node, and restart. An empty steps list with empty expectations requests no device evaluation. This runner cannot interpret arbitrary gestures or visually inspect canvas output.

Only standalone APKs with a primary classes.dex and contiguous secondary partitions are supported. The archive limit is 50,000 entries and 1 GiB expanded data. Assembly uses API 28 and one worker. The workflow reuses compiled resources and the binary manifest. It checks non-signature payload bytes after packaging and signs each output with a disposable key. It does not reconstruct release identity, handle split sets, or guarantee that specialized native packaging requirements survive. Large apps may exceed time, memory or disk limits.

## Regenerate the private notebook

From a clean checkout containing the original private artifact downloads, run the lightweight Python packager below. It checks both APK hashes against the committed manifest and refuses to overwrite a notebook. Override --trip and --fare to locate identical original APKs. Rebuilding with a fresh key will change the hashes and requires a separately recorded fixture revision.

```sh
python3 -m scripts.prepare_phase1 --out runs/ReDexter-Phase1-copy.ipynb
```
