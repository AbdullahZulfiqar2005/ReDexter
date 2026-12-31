> Historical checkpoint before Android testing. See [Field Trip](FIELD_TRIP.md) and [River Ferry](../../benchmarks/RESULTS.md) for later emulator evidence. The counts below describe an earlier revision.

# Morning report · 31 December 2026

**Seedhi baat** — ReDexter ab ek Smali file ko aasaan code mein dikha sakta hai. Aap allowed number ya operator badlein, to sirf wohi token original file ki copy mein badalta hai. Jis method ko tool samajh nahin sakta, usay read-only rakhta hai. Abhi APK bana kar phone par chalana baqi hai.

## Results at this checkpoint

| Measured item | Result |
|---|---|
| Lightweight regression tests | 264 passed including 172 RSmali tests, four excluded |
| Recognized instruction forms | 46 |
| Paired example in the independent Python model | 36 of 36 observations matched |
| Wrong increment of 3 | Text checks passed, five behavior checks failed |
| Android assembly and real device results | Unmeasured |

**Why this matters** — 3 add karne wali file text checks pass kar gayi. Lekin do taps ka result 4 ki jagah 6 tha. Alag Python check ne ghalti pakar li. Phone par chalne ka proof abhi baqi hai.

[Offline editor instructions](README.md#offline-browser-editor) · [Run the paired experiment](README.md#one-command-experiment) · [Check the numbers](README.md#counter-behavior-checks-in-python)

## See the change

From the repository root, run `python3 -m redexter.rsmali demo`. It uses the owned [Counter](../../fixtures/rsmali/Counter.smali) example and writes no files. [Saved output](demo.txt) · [Readable version](../../fixtures/rsmali/Counter.rsm)

| Requested edit | Actual exported token | Independent arithmetic check |
|---|---|---|
| count + 1 → count + 2 | 0x1 → 0x2 | Two increments from zero give 4 instead of 2 |
| a + b → a − b | add-int → sub-int | Inputs 9 and 4 give 5 instead of 13 |

The test reads the two instruction patterns from the exported text and calculates the result in Python. This checks two expressions only. It does not execute Dalvik bytecode. The CLI also exported a separate byte-identical control. A literal of 200 was rejected for the signed 8-bit instruction. Undo restored the view and backed up the invalid edit.

## What the numbers mean

Implementation commit `8889c6f` passed the demo transcript comparison and 181 lightweight tests in a fresh local clone. This includes 89 new RSmali tests and 92 existing tests. Four Java-related tests were excluded. No local Android build, model inference, paid compute or emulator was used.

| Owned fixture | Readable methods | Recognized instructions in readable methods | Distinct forms used |
|---|---:|---:|---:|
| Counter | 4 of 5 | 12 | 8 |
| Score | 2 of 2 | 8 | 7 |

The Counter string method stays read-only. Score exercises an instance receiver, a loop and a debug line. Separate generated test cases cover all 29 recognized instruction forms at least once for a no-op. Only selected operators and integer literals are editable. Counts exclude labels and instructions inside opaque methods.

These are small, intentionally chosen fixtures. **Real APK success remains unmeasured.** The earlier Java reconstruction results belong to a different pipeline. There is no evidence yet for a 90% success claim.

## What comes next

[Next task and Antigravity prompt](../../TASKS.md) · [Compiler and CLI guide](README.md) · [Full roadmap](../../PROJECT.md)

Directory support comes first because a single app can contain multiple classes and DEX partitions. Then measure an unedited control and an intentional edit independently on isolated Android infrastructure. The static comparison page remains available alongside the offline plan editor.

## Extended session

The single-file baseline above was followed by directory support in c0c2376 and 46 integer instruction forms in 3c044ec. Partitioned trees keep resources and empty folders. The new [one-command experiment](README.md#one-command-experiment) passed two byte-identical runs. A local example is in runs/paired-counter/. The combined suite passed 259 tests with four exclusions at this checkpoint. These results still measure text only.

An [offline browser editor](README.md#offline-browser-editor) now lets you select a class, filter methods, edit allowed values and download a plan. The Python compiler still performs export validation. Simulated browser checks covered editing and undo. A real browser download remains untested.
