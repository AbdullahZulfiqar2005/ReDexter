# ReDexter — Implementation Progress & Verification Report

**Project:** ReDexter — Smali-Guided Agentic Reconstruction of Buildable Android Applications  
**Goal:** Publishable pre-graduation research paper (May 2027) + high-impact open-source GitHub CLI & reproducible benchmark  
**Last Updated:** 2026-12-24

---

## Summary of Completed Phases

| Phase | Scope | Status | Key Evidence / Artifact |
| :--- | :--- | :--- | :--- |
| **Phase 0** | Environment, Toolchain & Workspace Setup | **Done** | [manifests/toolchain.json](file:///home/abdullah/Preparation/ReDexter/manifests/toolchain.json), [pyproject.toml](file:///home/abdullah/Preparation/ReDexter/pyproject.toml) |
| **Phase 1** | Controlled Fixture (`fixtures/Counter`) & Full Round Trip (A → B → D → Clean APK) | **Done** | [fixtures/Counter](file:///home/abdullah/Preparation/ReDexter/fixtures/Counter), `runs/counter/repaired_d/.../app-debug.apk` (`3.16 MB`) |
| **Phase 2** | Deterministic Reconstruction Engine (Stages 0, 1, 2 — Condition B) | **Done (v2)** | [pruner.py](file:///home/abdullah/Preparation/ReDexter/redexter/stages/pruner.py), [stabilizer.py](file:///home/abdullah/Preparation/ReDexter/redexter/stages/stabilizer.py), [builder.py](file:///home/abdullah/Preparation/ReDexter/redexter/stages/builder.py) |
| **Phase 3** | Dependency-Ordered, Smali-Guided Repair Engine (Stage 3 — Conditions C & D) | **Done** | [java_parser.py](file:///home/abdullah/Preparation/ReDexter/redexter/analysis/java_parser.py), [javac_parser.py](file:///home/abdullah/Preparation/ReDexter/redexter/analysis/javac_parser.py), [smali_aligner.py](file:///home/abdullah/Preparation/ReDexter/redexter/analysis/smali_aligner.py), [validator.py](file:///home/abdullah/Preparation/ReDexter/redexter/repair/validator.py), [loop.py](file:///home/abdullah/Preparation/ReDexter/redexter/repair/loop.py) |
| **Phase 4** | Resumable Colab Notebook & Verification Unit Tests | **Done** | [notebooks/repair.ipynb](file:///home/abdullah/Preparation/ReDexter/notebooks/repair.ipynb), [tests/](file:///home/abdullah/Preparation/ReDexter/tests) (**7/7 passing**) |
| **Phase 5** | F-Droid Screening (19 APKs), 5-App Pilot Selection & Baseline Blocker Taxonomy (B v1–v5) | **Done** | [manifests/apps.csv](file:///home/abdullah/Preparation/ReDexter/manifests/apps.csv), [results/runs.csv](file:///home/abdullah/Preparation/ReDexter/results/runs.csv), [results/pilot_baseline_v5.json](file:///home/abdullah/Preparation/ReDexter/results/pilot_baseline_v5.json) |
| **Phase 6** | Colab-Ready Paired C/D Queue (`export-requests` / `apply-responses`), Stage 4 ADB Verifier (`verify`), Git Init & GitHub `README.md` | **Done** | [results/pilot_requests.jsonl](file:///home/abdullah/Preparation/ReDexter/results/pilot_requests.jsonl), [notebooks/repair.ipynb](file:///home/abdullah/Preparation/ReDexter/notebooks/repair.ipynb), [redexter/verify/runtime.py](file:///home/abdullah/Preparation/ReDexter/redexter/verify/runtime.py), [README.md](file:///home/abdullah/Preparation/ReDexter/README.md) |
| **Phase 7** | First Live Colab Pro GPU Run (`NVIDIA L4`, `Qwen2.5-Coder-7B-Instruct`) & Local C vs. D Replay | **Done** | [results/pilot_responses.jsonl](file:///home/abdullah/Preparation/ReDexter/results/pilot_responses.jsonl), [results/colab_runtime_metadata.json](file:///home/abdullah/Preparation/ReDexter/results/colab_runtime_metadata.json), `runs/unitconverterultimate/repair_artifacts/` |
| **Next** | Prune `okhttp3`/`okio`/`retrofit2` on `unitconverterultimate` (down to 3 app-owned errors!), clear remaining pilots, and run full C vs. D + Stage 4 device checks | **Next** | Ready for next Colab batch & on-device `redexter verify` |

---

## 1. Controlled Fixture Round Trip (`fixtures/Counter`)

Verified the entire pipeline end-to-end on our controlled Java fixture (`com.redexter.counter`, SHA-256 `4daf45a2fc7b04a75dc6d4ea059135a2433037cbd8a33e96237f5d0ce6807077`):

| Arm / Stage | Outcome | Key Metrics |
| :--- | :--- | :--- |
| **A — Raw JADX Export** (`raw_assemble`) | **FAIL** (`exit=1`) | 2,046 decompiled Java files; failed in `76.79s` |
| **B — Deterministic Stages 1 & 2** | **Resources PASS (`exit=0`)** / **Javac FAIL (`exit=1`)** | Pruned **2,046 → 4 Java files** (99.8%), pruned **4,246** colliding library resources, `:app:processDebugResources` passed (`26.38s`); isolated **2 real JADX synthetic-lambda errors** (`this.f$0` in `MainActivity.onCreate`) |
| **Stage 3 — Java-to-Smali Alignment** | **PASS (100%)** | **9/9 methods matched**, 0 ambiguous, 0 unresolved |
| **D — Smali-Guided Repair (Replay) + `assembleDebug`** | **PASS (`exit=0`)** | 1 validated patch (`MainActivity.onCreate`), clean `:app:compileDebugJavaWithJavac` + `:app:assembleDebug` → rebuilt APK **`3,163,591 bytes`** |

---

## 2. F-Droid Candidate Screening & 5-App Pilot Selection (`Execution_Plan.pdf` §05)

- **19 real F-Droid releases** downloaded and inspected for native `.so` libraries, DEX count, app-level `.kotlin_module` presence, APK size, SHA-256, license, and F-Droid source commits.
- **Excluded (recorded before measuring repair):**
  - `com.apps.adrcotfas.goodtime` — `native_so(8)`
  - `com.ferrarid.converterpro` — `native_so(12);large_apk(57.4MB)`
  - `org.fossify.clock` — `native_so(4)`
  - `org.fossify.notes` — `native_so(4)`
  - `net.gsantner.markor` — `kotlin_app(5)`
- **5 Pilot Apps Selected** (deterministic alphabetical order by package name within each category, `Execution_Plan.pdf` §05.4):

| # | Category | `app_id` | Package | Version Code | Size | License |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| 1 | Calculator | `opencalculator` | `com.darkempire78.opencalculator` | 53 | 2.25 MB | GPL-3.0-only |
| 2 | Converter | `unitconverterultimate` | `com.physphil.android.unitconverterultimate` | 50703 | 3.31 MB | Apache-2.0 |
| 3 | Counter | `tsukanov_counter` | `me.tsukanov.counter` | 36 | 2.37 MB | Apache-2.0 |
| 4 | Notes | `notepad` | `com.nononsenseapps.notepad` | 72700 | 3.14 MB | GPL-3.0-or-later |
| 5 | Timer | `deskclock` | `com.best.deskclock` | 2041 | 7.02 MB | GPL-3.0-only |

---

## 3. Five-App Pilot Baseline Results (Condition A vs. Condition B)

| Pilot App | Cond. A (Raw JADX) | Java Files (Before → After Pruning) | Cond. B v1 (Last Stage) | Cond. B v2 (After 4 New Rules) | Java→Smali Alignment Rate |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `opencalculator` | **FAIL** (`mergeDebugResources`: `.9.png`) | 1,472 → 1,299 | **FAIL** (`processDebugResources`: missing app `<attr>`) | **FAIL** (`mergeDebugResources`: dup AAR `<attr>`) | 2,452 / 6,326 (**38.8%**, 0 amb) |
| `unitconverterultimate` | **FAIL** (`mergeDebugResources`: `.9.png`) | 2,441 → 622 (v4) | **FAIL** (`processDebugResources`: comma float + constraint attrs) | **Resources PASS (`exit=0`)** → **`javac` reached!** (v3: 9 parse errs in `rx`/`gson`; v4 after pruning `rx`/`gson`: **34 app errors** in `com/physphil/android` + 66 in `simple-xml`/`stax`) | **9,453 / 10,378 (91.1%**, 1 amb) |
| `tsukanov_counter` | **FAIL** (`mergeDebugResources`: `.9.png`) | 1,320 → 1,232 | **FAIL** (`processDebugResources`: missing app `<attr>`) | **FAIL** (`mergeDebugResources`: dup AAR `<attr>`) | 18 / 6,311 (**0.3%**, 0 amb — R8/obfuscated) |
| `notepad` | **FAIL** (`mergeDebugResources`: `.9.png`) | 1,642 → 824 | **FAIL** (`mergeDebugResources`: `.9.png`) | **FAIL** (`mergeDebugResources`: dup AAR `<attr>`) | **6,476 / 6,767 (95.7%**, 0 amb) |
| `deskclock` | **FAIL** (`compileSdk 37` missing) | 2,660 → 2,539 | **FAIL** (`android-37` missing) | **FAIL** (`checkDebugAarMetadata`) | 519 / 14,161 (**3.7%**, 0 amb — R8/obfuscated) |

---

## 4. Ranked Blocker Taxonomy & Rule Progression (B v1 → B v4)

1. **Duplicate Library `<attr>` Definitions vs. Injected Maven AARs (4/5 apps — RESOLVED by Rule 5 in B v3):**
   - Implemented **Rule 5 (`_deduplicate_aar_values`)** in [stabilizer.py](file:///home/abdullah/Preparation/ReDexter/redexter/stages/stabilizer.py): harvests exact colliding `<attr>` names from Gradle's transformed Maven AAR `values.xml` files and prunes only AAR-owned entries while preserving 100% of app-owned custom attributes (deduplicated 456–1,433 entries per app).
   - **Impact:** `unitconverterultimate` **cleared `:app:processDebugResources` (`exit=0`)** and reached `:app:compileDebugJavaWithJavac`; `opencalculator` and `notepad` cleared `:app:mergeDebugResources` completely (leaving only 4 and 20 `aapt2` lines respectively).
2. **Unpruned Pure-Java Third-Party Libraries (`rx/`, `com/google/gson/`, `org/simpleframework/xml/`):**
   - Adding package-marker pruning for `gson` and `rxjava` in [pruner.py](file:///home/abdullah/Preparation/ReDexter/redexter/stages/pruner.py) shrunk `unitconverterultimate` from **2,441 → 622 Java files**, eliminated all 9 syntax errors, and exposed **34 real app-level `javac` errors in `com/physphil/android`** (ready for Stage 3 C vs. D Smali-guided repair!).
3. **JADX Compiled `.9.png` Nine-Patch Corruption (4/5 apps in Raw A — RESOLVED by Rule 2):**
   - Copying decoded `.9.png` files from Apktool (`decoded/res/`) eliminated `.9.png` build failures completely.
4. **JADX Locale-Formatted XML Vector Floats (1/5 apps — RESOLVED by Rule 4):**
   - Regex sanitization fixed `viewportWidth="1,204.7059"` → `1204.7059` in `unitconverterultimate`.
5. **JADX Raw Hex Flag/Enum Values in `values.xml` (2/5 apps — `opencalculator` [4 errors], `tsukanov_counter`):**
   - `aapt2` rejects JADX's raw hex strings like `expected flags but got (raw string) 0x200` / `0x800013` in styles; Apktool's decoded `values/styles.xml` resolves these to symbolic flag names.
6. **R8 / ProGuard Minification in Release F-Droid APKs (2/5 apps — `tsukanov_counter`, `deskclock`):**
   - Unobfuscated pilots (`unitconverterultimate` 91.1%, `notepad` 95.7%) align cleanly to Smali, while R8-minified releases (`tsukanov_counter` 0.3%, `deskclock` 3.7%) diverge when JADX deobfuscates names.

---

## 5. Next Concrete Milestone

1. **Prune `simple-xml` / `stax` & Export First Real F-Droid C vs. D Repair Queue on `unitconverterultimate`:** Isolate the 34 `com/physphil/android` errors, align each failing method to Smali, and generate paired `C_java_only` vs. `D_java_plus_smali` JSONL requests for [notebooks/repair.ipynb](file:///home/abdullah/Preparation/ReDexter/notebooks/repair.ipynb).
2. **Clear Remaining 4 Resource Errors on `opencalculator` & 20 on `notepad`** (using Apktool's decoded `values/styles.xml` for raw hex flags) so 3+ of 5 pilot apps reach `javac`.
3. **Run Paired Colab GPU Inference (C vs. D)** and record the first real F-Droid comparative ablation table + emulator UI Automator verification.
