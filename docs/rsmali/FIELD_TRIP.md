# Field Trip · first verified Android round trip

**31 December 2026** · [Open the visual walkthrough](field-trip.html) · [Machine-readable evidence](field-trip.json) · [Hosted run 52930328226](https://github.com/AbdullahZulfiqar2005/ReDexter/actions/runs/52930328226)

Download or open the HTML locally. It is self-contained. The screenshots, source snippets, highlights and checksums are embedded.

## Result

| Variant | APK assembled and signature verified | Android 11 emulator text | DEX comparison |
|---|---|---|---|
| Original | Yes | Trail #1: 7 | Reference |
| No-edit rebuild | Yes | Trail #1: 7 | Byte-identical to original |
| Edited rebuild | Yes | Ridge #2: 15 | Different as intended |

The worker installed all three versions of the same app sequentially. It captured each screen and read the displayed text with Android UI Automator. The local checker also verified the package name in the UI tree. No Android builds or emulators ran on the owner's laptop.

**Seedhi baat** — Humne apni chhoti Android app banayi. Uska code Smali se RSmali mein dikhaya aur teen jagah badla. Baghair edit ke dobara banayi gayi app ne 7 dikhaya. Edit ke baad emulator par 15 aaya. Abhi is se doosri apps ki success rate ka pata nahin chalta.

## What changed

| Method | Input token | Output token | Reason |
|---|---|---|---|
| title | `"Trail #1: "` | `"Ridge #2: "` | Change the screen label. The hash inside quotes is text. |
| score | `0x3` | `0x4` | Store four points in the Trip object. |
| bonus | `0x2` | `0x5` | Add five when the switch receives ten. |

The original path sums 3 + 2 + 1 to reach 6 and adds 1. The new path sums 4 + 3 + 2 + 1 to reach 10 and adds 5. The object field, call targets, loop and switch keys remain fixed. The actual disassembly matched the expected output for both rebuilds. The activity and its unsupported instructions survived unchanged.

## How the experiment worked

1. The owned [Field Trip fixture](../../fixtures/FieldTrip) contains a manifest, a small text asset, an Android activity and a Trip class written in Smali. The [cloud script](../../scripts/field_trip_cloud.sh) assembled a DEX, packaged it, aligned the APK and signed it with a temporary key.
2. The script extracted classes.dex from the original APK. Baksmali disassembled that extracted DEX. ReDexter received the resulting directory. The authored fixture and the disassembly can differ in line order, blank lines and label names.
3. The [plan generator](../../scripts/field_trip.py) matched each target by method and exact RSmali text. It required one match per edit, stored hashes and line numbers and executed a paired experiment. The control had no token changes. The edited arm had exactly three.
4. The worker assembled each tree separately, reused the owned manifest and assets, checked signatures, compared the packaged note with its original bytes and disassembled both rebuilt APKs. The original and control DEX hashes matched. The signed APK hashes differ.
5. The hosted emulator ran the three launch checks. The [artifact checker](../../scripts/trip_evidence.py) compared downloaded checksums, package contents and UI text. It replayed the source edits in a clean temporary directory, compared the edited source and reports and audited 15 files. The generic text report records assembly and device as not_run because those belong to the separate Android job.
6. The [walkthrough generator](../../scripts/trip_walkthrough.py) used those verified artifacts to show each method and the actual Android screenshots. A seventh section shows the separate FileLabel example, which was tested in Python only.

## Feature boundaries

- **Strings and variables.** Edit supported quoted string literals, signed integer literals and selected operators. Canonical alias names describe registers and may differ from original source variable names.
- **Methods and objects.** See typed calls, adjacent results, constructor calls, object moves and reads or writes of fields. The compiler keeps targets, member names, register allocation and descriptors fixed. It does not resolve a full class hierarchy.
- **File handling.** Source ZIPs and directory projects preserve file bytes and empty directories. The FileLabel example changes a path string used with java.io.File. It performs no disk I/O in the editor. Android file operations more complex than supported method patterns stay opaque.
- **Control flow.** Loops, joins, comparisons and single trailing packed or sparse switch tables are supported in the integer subset. The example uses a sparse switch. Packed switches were checked offline. Exceptions, multiple tables and mixed reference branches are read-only.
- **Evidence.** Supply an independent source and intended plan to the audit command. The checker shares compiler code, so independent Android checks remain valuable. See the [compiler guide](README.md) for exact constraints and offline commands.

## Reproduce

The [GitHub Actions workflow](../../.github/workflows/field-trip.yml) is manual. It uses a hosted Ubuntu runner, Android build tools 35.0.0 and an API 30 x86_64 emulator. SDK, emulator and distribution packages are not fully pinned. Repeated runs can differ in signing key, archive timestamps and screenshot pixels. Never reuse the disposable debug key for distribution.

```sh
gh workflow run field-trip.yml --ref main
gh run list --workflow field-trip.yml --limit 3
```

After a successful run, use its actual numeric run ID and a new local download directory. Artifact retention is seven days. The checked-in HTML and JSON remain available after expiry.

```sh
RUN=52930328226
gh run download "$RUN" -n field-trip -D "runs/download-$RUN"
python3 -m scripts.trip_walkthrough "runs/download-$RUN" "$RUN" "runs/report-$RUN.html"
```

The first hosted attempt built all APKs but could not locate sdkmanager. The second timed out waiting for ADB. The third added explicit emulator paths, runtime dependencies, software rendering and startup diagnostics and passed. These retries were infrastructure fixes on the same test app.

## Interpretation and next experiment

This demonstrates one intentionally small app and one visible scenario. It does not measure the 25 historical Java reconstruction apps or establish a 90% success rate. The current packaging job relies on an owned manifest and known assets. It does not reconstruct arbitrary APK resources, split APKs or release signatures. The subsequent [River Ferry benchmark](../../benchmarks/RESULTS.md) exercised a Java-compiled app with resources, persistent state and a negative control. The [external pilot](../../benchmarks/NEXT.md) is the next planned evaluation.
