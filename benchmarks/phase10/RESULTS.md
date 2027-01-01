# Phase 10 results · Partial method readability

The Colab projection pass processed the saved F-Droid APK source: 24,530 classes and 129,161 methods. Every unchanged Smali export matched the original text byte for byte. The classification below describes the displayed view, not Java equivalence or APK behavior.

| APK scope | Classes | Verified | Projected | Mixed | Declarations | Raw | Editable methods |
|---|---:|---:|---:|---:|---:|---:|---:|
| Whole APK | 24,530 | 17,170 | 104,855 | 2,019 | 5,117 | 0 | 13,875 |
| `org.fdroid` | 3,890 | 1,933 | 15,052 | 215 | 416 | 0 | 2,362 |

Projected statements are a readable presentation of instructions. They do not assert type checking or equivalent Java semantics. 5,819 projected instruction rows retained explicit `smali |` markers in the whole APK. 5,117 declaration-only methods remain categorized separately. String edits are available only where the existing scanner independently found a unique operand.

`MainActivity` improved from 0 of 19 methods readable under the strict grammar to 19 methods with projected statements. Its view changed from 591 to 250 lines. Nine individual string edits passed the in-memory edit check. No APK was assembled or run on Android during this phase, and this result is for one APK only.

The verified view and source maps were installed under `runs/myapp2/project/`. The previous files are preserved under `runs/myapp2/before-phase10/`. A one-class browser editor is at `runs/myapp2/MainActivity.html`. These are local private run artifacts and are not benchmark evidence for publication.
