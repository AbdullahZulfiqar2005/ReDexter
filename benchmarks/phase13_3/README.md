# HomeServe development comparison · Phases 13.3 through 15

This private Colab CPU experiment used one authorized APK, one edited class and one 65-class partition. The [previous disposable run](../phase13_2/README.md) took 137.76 seconds. The new runs used one VM and different edits. Times include local preparation, upload, remote work, download, verification and extraction. Session shutdown was separate. These observations are unpaired and include network and VM variability.

| Run in execution order | Elapsed | Scoped comparison |
|---|---:|---|
| 13.3 cold prompt edit | 99.64 s | Pass |
| 13.3 warm prompt edit | 32.75 s | Pass |
| 13.4 trial with JVM tuning and stored APK | 31.17 s | Pass |
| 13.4 parallel setup and faster compression | 29.12 s | Pass |
| 13.4 repeat | 29.56 s | Pass |
| 15 constructor greeting | 31.12 s | Pass |

The first warm edit missed the 30-second goal. Tool installation had taken 41.24 seconds cold. Cached partition loading took 0.02 seconds on the first warm run. The final configuration dropped the JVM flag, overlapped fresh test key generation with input verification, used level 1 compression for APK packaging and stored the signed APK directly in the result ZIP. Packaging and alignment fell from 3.95 seconds on the first warm run to 1.47 and 1.44 seconds. Two of three warm builds on the final packaging path finished below 30 seconds. The last build used an updated renderer and a different edit.

All six builds exported one token edit, assembled classes9.dex, passed signing and payload checks, and passed strict comparison on the rebuilt partition. A second local check read each downloaded APK, compared the 14 DEX entries and 262 non-signature payload hashes with the input and checked the actual marker bytes. Only classes9.dex changed. The greeting build contained the new greeting once, with the old greeting and prior prompt markers absent. No Android device test was performed.

## Reading and editing

Phase 14 folds an assignment immediately followed by returning its result, simple two-arm returns and single-entry post-test loops. Phase 15 exposes unique constructor strings and selected same-width integer operators. Regenerating the 65 views changed 47 files and removed 108 lines net. All 65 untouched views exported byte-identical Smali. Header changes contribute to the file count. Six methods exposed projected operator choices. The conditional expression and post-test loop examples were exercised on synthetic fixtures only. Operator changes were checked at the Smali level. The constructor greeting was also assembled in Colab.

This is a development sample. It does not establish general APK success, human readability or runtime behavior. The full-build mismatches from Phase 13 remain separate. Next measure a larger partition, record repeated cold and warm times, and observe the greeting on a disposable Android device.
