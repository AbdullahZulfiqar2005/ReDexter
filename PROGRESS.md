# RSmali checkpoint · 2 January 2027

**[Phase 18](docs/research/README.md)** · Literature review, competitor matrix, two-page proposal, architecture, manuscript opening and supervisor materials completed. The [paired evaluation](docs/research/STUDY_DESIGN.md) awaits design review. No new Android results or human observations. The demo and 571 lightweight tests passed with four exclusions.

**[Phases 16 and 17](benchmarks/phase17/README.md)** · The owned arithmetic rewrite passed DEX assembly and disassembly. Five direct and five untouched rebuilds passed strict comparison after a runner path fix. Only one app had a qualifying string. That edit passed and the wrong edit was detected. No eligible arithmetic methods were found in 120 package-matched methods. Device behavior remains untested. The demo and 571 lightweight tests passed with four exclusions.

**[Phases 13.3–15](benchmarks/phase13_3/README.md)** · Six signed HomeServe edits passed scoped checks. Final warm prompt builds took 29.12 and 29.56 seconds. The greeting build took 31.12 seconds. All 65 unchanged classes preserved exact Smali bytes. The VM was stopped. The demo and 546 lightweight tests passed with four exclusions. Android behavior is untested.

**[Phase 13.2](benchmarks/phase13_2/README.md)** · Targeted inspection took 86.45s on retry. One prompt edit took 137.76s end to end. All 65 classes in the rebuilt partition passed strict comparison and 13 DEX files were reused byte for byte. Device behavior remains untested. 540 lightweight tests passed with four exclusions.

**[Phase 13](benchmarks/phase13/README.md)** · One paired full APK comparison saved 39.4% elapsed time. Export fell from 829.17s to 42.13s. Generation now takes 412.61s. Both reports list the same 16 strict mismatches. Device behavior remains untested. The demo and 531 lightweight tests passed, with four exclusions.

**[Phase 12 expression recovery](benchmarks/phase12/README.md#second-pass--expression-recovery)** · Both targeted APK rebuilds passed strict comparison for 65 regenerated classes. The seven-class preview also passed unchanged export. The lightweight suite passed 525 tests with four exclusions. Device behavior remains untested.

**[Phase 12](benchmarks/phase12/README.md)** · Seven selected classes passed unchanged export and a mapped prompt edit passed in memory. A separate small Field Trip run passed strict comparison in 70.34 seconds including setup. The lightweight suite passed 518 tests with four exclusions. Large-app timing and Android behavior remain unmeasured for this revision.

**[Large APK recovery](docs/rsmali/APK.md#recover-a-large-result)** · A private no-edit run extracted 173,599 entries (3.49 GiB) after the previous 2 GiB limit blocked delivery. All 42,410 classes exported unchanged. Signature and payload checks passed. Strict comparison found 21 omitted false values and one omitted zero in 16 dependency files. Android behavior remains untested.

**[Phase 11](benchmarks/phase11/README.md)** · Both fixture edits survived assembly on Colab. F-Droid MainActivity now shows eight structured conditions. All 15 previously reported files differ only by 29 omitted initializers. Strict comparison still fails. Android launch evidence is pending. The lightweight suite passed 509 tests with four deliberate exclusions.

**Instance method readability** · A separate offline check on a single-class Android wrapper improved coverage from one to all seven methods. The view shrank from 169 to 46 lines. An unchanged export matched the saved Smali byte for byte. Seven independent literal edits each changed one token. This was a text check. The previously signed APK and Android observations are unchanged.

**[APK CLI](docs/rsmali/APK.md)** · Three separate private CPU Colab runs on the owned Field Trip APK passed signature, payload and strict checks. The unchanged run exported zero edits. The string replacement and saved-project integer change each exported one edit. No device tests ran. The demo and 297 focused tests passed, with 477 passing and four excluded in the lightweight suite.

**[Phase 9 diagnosis](benchmarks/phase9/RESULTS.md)** · All 25 direct rebuilds matched the saved DEX hashes. Removed field initializers explain all 24 direct structural failures. The apostrophe fix recovered four blocked string edits in a separate trial. All four compiled target checks passed, all four strict checks failed and Android behavior remains untested.

The demo and 297 focused tests passed. The lightweight suite passed 470 with four deliberate exclusions. Private Colab evidence was recovered and the VM released.

**[Phase 8 protocol](benchmarks/phase8/README.md)** · [Antigravity instructions](benchmarks/phase8/ANTIGRAVITY.md). The complete rerun at `f2aaaa9` produced 21 verified signed edits across 25 enrolled apps. One passed strict comparison with all controls. Android behavior remains untested.

[Phase 8 results](benchmarks/phase8/RESULTS.md) · The interrupted attempt remains separate.

The enrollment validator and report scorer passed nine synthetic tests. The frozen runner loaded in an isolated archive. The demo and 297 focused tests passed. The lightweight suite passed 453 with four exclusions.

## Phases 6 and 7 · Android behavior and evidence verification

[Android results](benchmarks/phase6/RESULTS.md) · [Replay](benchmarks/phase7/README.md) · [Public summaries](benchmarks/phase7/hosted.json)

Authorized public-input run 52990646251 at 7fc1245 observed 31 Android 11 cases and 92 UI snapshots. All six edits and their controls passed the registered scenarios. The wrong Heading Calculator control was correctly distinguished. All 31 payload inventories matched the archived DEX and non-signature contents. The rebuilds were freshly signed. Five apps also passed strict comparison. Clean Timer's strict failure remains.

The private software emulators stopped during boot or setup. Replay verified all three recovered Android 8.1 checkpoints with 0 of 31 cases run in each. Exact-file behavior remains unmeasured. The Colab VM was released.

The Python demo passed. The focused RSmali and fare suite passed 297 tests. The lightweight suite passed 444 with four deliberate exclusions. Re-aggregating the six job logs reproduced the published JSON byte for byte.

## Phase 5 · Reviewed call arguments

[Trial results](benchmarks/phase5/RESULTS.md) · [Example and commands](benchmarks/phase5/README.md)

Targets registered at 7321537. Compiler and runner frozen at 0110369. The reviewed retries for Heading Calculator, PhoneFoneFun and Signboard passed export, assembly, signature, payload and strict re-disassembly. All three direct comparisons found one intended change. The wrong control also passed the build checks. No device observations were made. The earlier failures remain in their original cohorts.

Private evidence is in `runs/phase5/private.zip` and `runs/phase5/comparison.json`. The receipt contains three originals and thirteen rebuilds. The owned example changed setText while leaving the identical setHint literal intact. Offline suite passed 415 tests with four exclusions.

## Phase 4 · Read-only target discovery

[Results](benchmarks/phase4/README.md) · [CLI and review workflow](docs/rsmali/README.md#find-a-string-when-a-method-name-has-changed)

Revision 04ecf10 scanned four pinned originals in private Colab. Seven exact locations across 97 classes included one candidate each for Heading Calculator and Signboard. The Chess Clock control matched. PhoneFoneFun remained blocked. Private context is saved at `runs/phase4/private.json`. There were no app edits, builds or device runs in this trial.

On the owned Label fixture, explicit selection generated the expected plan. The paired export preserved the untouched tree and changed one token. The audit checked ten files. The lightweight suite passed 385 tests with four exclusions.

## Phase 3 · Partial string edits

[Results](benchmarks/phase3/RESULTS.md) · [Preview](benchmarks/phase3/preview.html) · [Protocol and commands](benchmarks/phase3/README.md)

Registered at d557cad and tested at a47804c. On the five repeat apps, three requested edits exported and signed. Chess Clock and Page passed strict comparison. Clean Timer failed strict comparison on both controls and the edit. All three signed changes matched their direct builds except for the intended literal. Heading Calculator and PhoneFoneFun blocked. The separate Signboard task also blocked. No UI checks ran.

The private receipt at `runs/phase3/private.zip` contains 27 APKs and reports. Local verification matched the protocol, reported changes, hashes, payloads and 31 rows. The owned offline audit checked ten files and one changed token. Lightweight suite passed 373 tests with four exclusions. The original Java pipeline remains separate.

## Phase 2 · External pilot build checkpoint

[First results](benchmarks/phase2/RESULTS.md) · [Reproduction](benchmarks/phase2/README.md) · [Research notes](docs/research/RESEARCH_NOTES.md)

The frozen pilot ran on private Colab CPU. All 26 rows were retained. Five exact Smali exports produced five signed no-op APKs. Four passed strict re-disassembly. All five matched direct assembly at the DEX level. Clean Timer failed both strict comparisons. All five requested edits and the wrong edit blocked before assembly. No device observations were made.

The private receipt in `runs/phase2/private.zip` holds five originals, fifteen rebuilds and the report. Local Python checks matched the manifest, app versions, SDK levels, artifact hashes, DEX and package payloads, CSV statuses and counts. The offline suite passed 340 tests with four exclusions. The compiler and Java pipeline were unchanged.

## Phase 1 · Colab handoff

The first private Colab run used revision `78598d1`. The archive passed integrity checks. All 13 CSV rows matched the JSON status records, the aggregate counts recomputed correctly, and the manifest and original APK hashes matched local copies. The archive contains reports only. The rebuilt APKs were not independently inspected locally.

| App | Readable | Editable | Exact no-op Smali | Requested edit builds |
|---|---:|---:|---|---|
| Field Trip | 5/8 | 4/8 | Passed | Title and points passed separately |
| River Ferry | 1/9 | 1/9 | Passed | Ticket passed. Long fee blocked at edit |

The reports show ten rebuilt variants passing signature and payload checks. Eight reassembled variants also passed disassembly comparison. Both no-op DEX hashes matched direct assembly. Only Field Trip matched its original DEX bytes. The wrong-price control built separately from the four requested edits.

**Behavior remains unmeasured in Colab.** No usable /dev/kvm was available. The earlier hosted observations below do not establish behavior of these builds. Next preserve the exact rebuilt APKs and their hashes for isolated device testing. The [Colab guide](benchmarks/colab/README.md) describes the runner. The offline baseline is 333 passing tests with four exclusions.

## River Ferry · earlier hosted checkpoint

| Reference | Evidence |
|---|---|
| Compiler `51e03d5` and fixture `7e75464` | Frozen independently of the first hosted run. |
| Harness `1d2c731` and [Android run](https://github.com/AbdullahZulfiqar2005/ReDexter/actions/runs/52939376866) | Four classes and nine methods. One readable method. One successful ticket edit, one blocked fee edit and a detected wrong price. |
| Diagnostic `00a21b4` and [assembly replay](https://github.com/AbdullahZulfiqar2005/ReDexter/actions/runs/52939972452) | The same input produced both DEX hashes. All twelve disassemblies matched. |
| [Results](benchmarks/RESULTS.md) and [JSON evidence](benchmarks/river-ferry-results.json) | 24 UI observations across six APKs. Local suite passed 314 tests with four exclusions. |

## Previous Field Trip result

The [Field Trip Android report](docs/rsmali/FIELD_TRIP.md) and [offline HTML](docs/rsmali/field-trip.html) supersede the earlier text-only checkpoint. Hosted run 52930328226 at 62d04a7 assembled, signed, disassembled and launched three APKs. The unedited DEX was byte-identical. Android showed Trail #1: 7 for both controls and Ridge #2: 15 after three edits. Local checks replayed the edits and audited 15 downloaded-source experiment files. The broader test suite passed 303 lightweight checks with four Java-related exclusions. No general APK success rate has been measured.

The current compiler covers 63 forms, including strings, method calls, object operations and switches. Source archives, fixture path handling and evidence verification are documented in docs/rsmali/README.md. Unsupported reference branches and exception handlers stay read-only. Old Counter maps require fresh import because title() now supports string edits.

## Historical milestones

- 8889c6f added the single-file compiler, view, preview and undo. The historical baseline passed 181 tests in a clean clone.
- c0c2376 added partition-aware directory projects, exact verification and per-class reporting. Duplicate owners within a partition, stale maps and failed exports are covered.
- 3c044ec expanded the integer subset to 46 forms. Old source maps can fail closed if a previously opaque method becomes readable. Retain prior views and reimport the original in a fresh directory in that case.
- dc7e682 added the checked one-command paired experiment. Two independent output bundles compared byte for byte.
- bec81d9 added the standalone editor. A simulated JavaScript DOM exercised reset, undo, validation and file switching. Python tests replayed embedded edits. An actual browser download remains untested.
- The independent bounded Python observations matched 36 expectations. A wrong increment passed text validation but failed five observations. The lightweight suite passed 264 tests including 172 RSmali tests. Four Java-related tests were excluded.

## Reproduce

Use the [quick start](README.md#try-it-offline), [lightweight test commands](AGENTS.md), [Field Trip instructions](docs/rsmali/FIELD_TRIP.md#reproduce) or [River Ferry guide](benchmarks/README.md#reproduce). Hosted artifacts expire. Saved reports remain available in the repository. Keep local generated results under the ignored runs/ directory.
