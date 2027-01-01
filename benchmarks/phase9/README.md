# Phase 9 · Structural diagnosis and targeted string retries

[Results](RESULTS.md) · The [Phase 8 comparison](../phase8/RESULTS.md) stays frozen. This is a diagnostic replication and a separate four-app follow-up using the same requests. Use only the authorized private inputs. Never commit original or rebuilt APKs, private manifests, XML screens, logs, or signing keys.

## Inspect the saved experiment locally

Run `python3 -m benchmarks.phase9` from the repository root in the original private workspace. Add `--no-open` to print the local report URL without launching a browser. The command needs the frozen Phase 8 manifest, four saved target class files and the original results9.zip under runs/. They are excluded from Git.

Each run creates a fresh private replay directory. It replays one class per app, checks the no-op and single changed token, and verifies the archived APK hashes. Open an editor to inspect the changed row or download a new plan. The APK links always refer to the saved Colab builds. This command does not build, install or run Android applications.

## Replicate the disassembly differences

Use a fresh private CPU Colab VM with Drive unmounted. Place a clean checkout at `/content/p9`. Copy only the completed Phase 8 manifest.json and report.json from the private run to that directory. Use the pinned F-Droid APKs there or let the diagnostic retrieve and hash-check them. Run in order from that directory. Keep stdout in files so a disconnected terminal cannot interrupt a build.

```sh
python3 -u -m benchmarks.phase9.compare > /content/direct.log 2>&1
python3 -m benchmarks.phase9.summarize . comparison.json
python3 -u -m benchmarks.phase9.retry > /content/retry.log 2>&1
python3 -m benchmarks.phase9.verify
```

The first command verifies the manifest digest and the original report. It rebuilds direct Smali once per app with the Phase 8 tool wrapper and compares the DEX hashes against both old direct and no-op arms. Identical DEX inventories allow one disassembly to represent both. The diagnostic counts only exact removals of a field initializer ending in false, null or 0x0. File additions, deletions, uneven line counts and every other substitution stay separate. This classification explains differences without changing any strict verdict.

The second build targets only the four previously blocked requests with the original method, DEX partition, old value and replacement. The new decoder accepts a Smali escaped apostrophe and decodes escape pairs before comparing strings. It keeps original token spellings and byte offsets, rejects ambiguous decoded values and never makes the surrounding unsupported instructions editable. The runner exports the full tree, verifies a single token change, assembles and signs the APK, verifies the DEX and resource inventory and re-disassembles. The verifier rechecks signatures, DEX and asset inventories and compares the original and rebuilt target classes after accounting for exactly one requested token. Save comparison.json, retry/report.json and the four retry APKs privately. The two build commands use independent temporary directories. The original experiment overlapped them after all four blocked inputs had been downloaded.

## Android checks

Use a separate private, disposable Linux worker with KVM, Android SDK command-line tools, emulator, JDK, aapt, zipalign, apksigner and Debian libsmali-java. Keep the worker free of accounts and personal data. Use a fresh output directory per index, 1 through 25. The command below illustrates index 1. Do not run on the owner's laptop.

```sh
REDEXTER_PRIVATE_WORKER=1 python3 -m benchmarks.phase9.runtime /private/phase8 /private/retry/report.json 1 /private/screens-01
```

The device worker downloads a pinned public release, checks the original, then rebuilds controls and edits with disposable signatures. It compares each DEX inventory to the matching Phase 8 arm or one of the four Phase 9 retries before testing. A match covers DEX contents and does not establish the original APK signature. The worker uses a fresh API 30 emulator per app, disables guest connectivity, reinstalls between variants, and captures both launch and restart. Keep XML private. Compare exact text from the intended package only. Missing or ambiguous original observations leave the baseline unverified. Require all controls before scoring requested behavior. Evaluate the intentionally wrong app separately.

All 25 historical tasks predict that the target appears on launch and restart. Several target methods concern later interactions. If the original fails that prediction, document it. Register any revised interaction separately before testing a new scenario. Do not reinterpret launch alone as a behavioral pass.
