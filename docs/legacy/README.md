# ReDexter

> **Historical Java workflow.** These instructions apply to the earlier reconstruction pipeline. For current RSmali work use the [compiler guide](../../docs/rsmali/README.md), [benchmark results](../../benchmarks/RESULTS.md) and [task queue](../../TASKS.md).

See the [research notes](../research/RESEARCH_NOTES.md) for the study design, measured outcomes and limitations.

For the historical fourth development run, see the [Colab handoff](COLAB_HANDOFF.md). It covers the single-APK command, the 25-app batch and how to interpret clean source builds.

**Smali-Guided Agentic Reconstruction of Buildable Android Applications**

**[Run the Expression Evaluator demo](../../examples/eval/README.md)** · Rebuild a pinned F-Droid calculator from recovered Java with two reviewed Smali-based fixes and a local Qwen loop repair. The original and rebuilt APKs matched on [nine UI checks](../../examples/eval/device-results.json) on Android 9. This assisted example is separate from the five-app pilot.

[![Python 3.10+](https://img.shields.io/badge/python-3.10+-blue.svg)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](../../LICENSE)
[![Android SDK](https://img.shields.io/badge/Android-AGP%208.7.3%20%7C%20Gradle%208.10.2-3DDC84.svg)](#quickstart)

Standard Android decompilers such as **JADX** produce readable Java source code for most methods in a compiled APK, yet running `jadx --export-gradle` followed by `gradle assembleDebug` fails on almost every real-world Android app — typically exploding with hundreds of resource, dependency, and compiler errors.

**ReDexter** is an end-to-end, compiler-verified reconstruction pipeline and reproducible research benchmark that pairs **deterministic Android build stabilization** with **exact Smali-aligned, anti-cheating LLM repair**.

> **Core Research Hypothesis:** Once deterministic library, manifest, and resource blockers are controlled, does supplying a repair model with the **exact aligned Smali bytecode** (lossless DEX ground truth) improve the rate of decompiled Android apps that rebuild cleanly, install, boot, and pass functional behavior checks compared to Java-only repair?

---

## System Architecture

```mermaid
flowchart TD
    APK["Input APK (DEX + Resources)"] --> JADX["jadx --export-gradle<br/>Draft Java + Gradle Skeleton"]
    APK --> APKTOOL["apktool d<br/>Lossless .smali + Decoded res/"]

    JADX --> S1["Stage 1: Third-Party Library Pruning<br/>META-INF/*.version + Package Fingerprinting -> Maven"]
    APKTOOL --> S2["Stage 2: Deterministic Resource & Manifest Stabilization<br/>.9.png Restore · Styles Sync · Float Fix · AAR Attr Dedup"]
    S1 --> S2

    S2 --> RES{"processDebugResources"}
    RES -->|Pass| S3["Stage 3: Dependency-Ordered, Smali-Guided Repair Loop<br/>Tree-sitter AST · Exact Dalvik Alignment · Anti-Cheating Validator"]
    S3 --> ASM{"assembleDebug"}
    ASM -->|Exit 0| S4["Stage 4: Runtime Verification<br/>adb install · Boot · logcat · UI Automator"]
```

---

## Why Naive LLM Decompilation Fails (and How ReDexter Solves It)

1. **Context Explosion (Library Noise) → Stage 1 Library Pruning:** 80–90% of classes inside an APK belong to third-party libraries (`androidx.*`, `material`, `gson`, `rxjava`, `simple-xml`, etc.). ReDexter extracts exact versions from `META-INF/*.version` and package markers, prunes decompiled library trees, and injects real Maven coordinates (e.g., shrinking `fixtures/Counter` from **2,046 → 4 Java files** and `unitconverterultimate` from **2,441 → 218 Java files**).
2. **Android Resource Pipeline Failures → Stage 2 Deterministic Stabilization:** Before touching Java, ReDexter resolves 6 recurring JADX/aapt2 blockers automatically:
   - AGP 8.7.3 + Gradle 8.10.2 + `kotlin-bom` / `kotlin-stdlib` stabilization
   - Apktool `.9.png` nine-patch border restoration
   - Apktool `values*/styles.xml` symbolic flag/enum sync (fixing JADX raw hex strings like `0x800013`)
   - JADX locale-formatted vector XML float sanitization (`1,204.7059` → `1204.7059`)
   - **AAR-aware `<attr>` deduplication** against Gradle's transformed Maven AAR `values.xml` (eliminating duplicate library attributes while preserving 100% of app-owned custom attributes)
3. **Method Misalignment & Cascading Errors → Stage 3 Tree-sitter + Exact Dalvik Alignment:** Parses Java with `tree-sitter-java`, clusters `javac` diagnostics via a file-level dependency graph, and maps failing methods to exact Dalvik descriptors (`Lcom/pkg/Cls;->add(II)I`, `<init>`, arrays, `Outer$Inner` nested classes). Ambiguous overloads are marked unresolved — never matched by name alone.
4. **LLM "Cheating" → Anti-Cheating Guardrails & Disposable-Copy Rollback:** Rejects out-of-scope edits, removed/altered signatures, emptied bodies, placeholder stubs (`return null;`, `return 0;`, `TODO`), and newly introduced unconditional throws (`UnsupportedOperationException`), and flags dropped `invoke-*` calls relative to Smali. Every candidate patch is compiled in a disposable copy and rolled back on regression.

---

## Controlled Evaluation Protocol (4 Comparable Conditions)

| Condition | Description |
| :--- | :--- |
| **A (`A_raw`)** | Untouched `jadx --export-gradle` build baseline. |
| **B (`B_deterministic`)** | Deterministic Stages 1 & 2 (library pruning + resource/manifest stabilization, zero LLM). |
| **C (`C_java_only`)** | Starts from B; supplies broken Java, `javac` diagnostics, and neighbor signatures. |
| **D (`D_java_plus_smali`)** | Identical to C + **exact aligned `.smali` method block** (same model, budgets, and stopping rules). |

---

## Preliminary Verified Results

### 1. Controlled Fixture Round Trip (`fixtures/Counter`)
- **Condition A (Raw JADX):** `FAIL` (`exit=1`, 2,046 decompiled Java files)
- **Condition B (Deterministic):** Pruned **2,046 → 4 Java files** (99.8% reduction), pruned 4,246 colliding library resources, `:app:processDebugResources` **PASS**, isolated 2 real JADX synthetic-lambda errors (`this.f$0` in `MainActivity.onCreate`).
- **Stage 3 (Smali Alignment + Repair):** **9/9 methods matched (100%)**, 1 validated patch, clean `:app:assembleDebug` (`exit=0`) → **rebuilt debug APK (`3.16 MB`)**.

### 2. Five-App F-Droid Pilot Paired Experiment (`enrolled = 5`, `pending = 0`)
Run on **Colab Tesla T4** with pinned **`Qwen/Qwen2.5-Coder-7B-Instruct@c03e6d358207e414f1eca0bb1891e29f1db0e242`** (`NF4`, `do_sample=False`, `max_input=8192`, `max_output=1024`) and verified on the dedicated **`redexter28` emulator (`emulator-5580`)**:

| Pilot App | B (`stage`, `errors`) | Condition C (`Java-only`) | Condition D (`Java + Smali`) | `redexter28` Behavior |
| :--- | :--- | :--- | :--- | :--- |
| `unitconverterultimate` | `javac` (`1` err, `2441→34` files) | **ASSEMBLED** (`1/1`, `763` tok) | **ASSEMBLED** (`1/1`, `1,247` tok) | **BOTH PASS** (`100%` UI match, `0` crashes) |
| `notepad` | `javac` (`18` errs) | `4/8` patches (`10,594` tok) | `4/5` patches (`20,854` tok) | Not assembled |
| `opencalculator` | `javac` (`45` errs) | `2/11` patches (`28,922` tok) | `2/5` patches (`37,458` tok) | Not assembled |
| `tsukanov_counter` | `javac` (`94` errs, R8) | `0/0` (unaligned R8) | `0/0` (unaligned R8) | Not assembled |
| `deskclock` | `processDebugResources` (API 37) | Blocked before repair | Blocked before repair | Not assembled |

- **Paired Totals (`results/paired_pilot/comparison.json`):** `A_raw = 0/5`, `B_deterministic = 0/5` (`4/5` reached `javac`), `C & D assembled = 1/5` (`both=1, only_C=0, only_D=0, neither=4`), `redexter28 behavior = 1/5` (`both=1`).
- **Proposal Efficiency vs. Context Cost:** Across 31 journaled GPU calls (`C=20, D=11`), Condition D achieved **63.6% proposal acceptance (`7/11`)** vs. Condition C's **35.0% (`7/20`)** with **6× fewer output tokens** (`2,266` vs. `13,587`), while incurring 2× input tokens (`57,293` vs. `26,692`) and 4 oversized prompt skips (`>8,192` tokens).

### 3. Fifteen-App Held-Out Evaluation (`v0.1-eval-freeze`, `enrolled = 15`, `pending = 0`)
Run completely hands-free via `--colab-cli` (`Tesla T4`, `NF4`, `165` GPU calls, `1.68 CCU` total cost, `0` oversized skips):
- **Condition A (Raw JADX):** `0 / 15` (`0.0%`)
- **Condition B (Deterministic Stages 1–2):** `0 / 15` assembled, **`8 / 15` (`53.3%`) reached `javac`**
- **Condition C (Java-only):** `0 / 15` assembled, **`18 / 78` (`23.1%`)** method patches accepted (`82,852` tokens; `currency` `10/12`, `privacyfriendlynotes` `3/3`)
- **Condition D (Java + Aligned Smali):** `0 / 15` assembled, **`17 / 87` (`19.5%`)** method patches accepted (`207,024` tokens — **2.9× input token overhead**; `D-only − C-only = 0.0 pp`)

See [`results/eval_15/EVAL_15_REPORT.md`](../../results/eval_15/EVAL_15_REPORT.md) and [`PROGRESS.md`](PROGRESS.md) for full tables, blocker taxonomy, and F-Droid provenance.

---

## Quickstart

### Prerequisites
- Linux with **JDK 17/21**, **Android SDK** (`ANDROID_HOME` with `platform-tools`, `platforms;android-34`, `build-tools;34.0.0`), **JADX**, **Apktool**, and **Python 3.10+** (`uv` recommended).

### Installation
```bash
git clone https://github.com/AbdullahZulfiqar2005/ReDexter.git
cd ReDexter
uv venv .venv
uv pip install --python .venv/bin/python -e ".[dev]"
```

### CLI Workflow
```bash
# 1. Inspect and record local toolchain versions
.venv/bin/redexter toolchain --save

# 2. Stage 0 (Condition A): Hash, JADX export, Apktool decode, untouched raw build
.venv/bin/redexter extract --apk inputs/counter.apk --run-dir runs/counter --app-id counter

# 3. Stages 1 & 2 (Condition B): Library pruning + resource/manifest stabilization
.venv/bin/redexter stabilize --apk inputs/counter.apk --run-dir runs/counter --app-id counter

# 4. Verify Java-to-Smali method alignment
.venv/bin/redexter align \
  --java-dir runs/counter/deterministic/app/src/main/java \
  --decoded-dir runs/counter/decoded

# 5. Export paired Condition C / D JSONL repair requests for Colab GPU inference
.venv/bin/redexter export-requests \
  --project-dir runs/unitconverterultimate/deterministic_v5 \
  --decoded-dir runs/unitconverterultimate/decoded \
  --javac-log runs/unitconverterultimate/logs_deterministic/02_javac.log \
  --app-id unitconverterultimate \
  --out results/pilot_requests.jsonl

# 6. Replay saved Colab responses.jsonl with anti-cheating validation & disposable-copy rollback
.venv/bin/redexter apply-responses \
  --project-dir runs/unitconverterultimate/deterministic_v5 \
  --decoded-dir runs/unitconverterultimate/decoded \
  --responses results/pilot_responses.jsonl \
  --arm D_java_plus_smali \
  --run-id unitconverterultimate_pilot

# 7. Stage 4: Install, launch, monkey smoke test, and check logcat crashes on device/emulator
.venv/bin/redexter verify --apk path/to/rebuilt-debug.apk --package com.example.app

# 8. Run automated unit test suite
.venv/bin/pytest -v
```

### Cloud GPU Inference (Google Colab)
Upload [`notebooks/repair.ipynb`](../../notebooks/repair.ipynb) and your exported `requests.jsonl` to Google Colab (T4 / L4 / A100). The notebook runs `Qwen/Qwen2.5-Coder-7B-Instruct` in deterministic decoding mode, flushes every response to durable `responses.jsonl` (safely skipping completed `request_id`s across restarts), and records GPU/VRAM/token/latency metadata.

---

## Repository Structure

```text
ReDexter/
├── redexter/
│   ├── cli.py                   # CLI entry point (toolchain, extract, stabilize, align, export-requests, apply-responses, verify)
│   ├── config.py                # Toolchain auto-discovery & RepairBudget defaults
│   ├── ledger.py                # Reproducible CSV ledgers (manifests/apps.csv, results/runs.csv)
│   ├── stages/                  # Stage 0 (extract), Stage 1 (pruner), Stage 2 (stabilizer, builder)
│   ├── analysis/                # Tree-sitter Java parser, javac diagnostic clusterer, exact Smali aligner
│   ├── repair/                  # C/D prompt builder, anti-cheating validator, budgeted repair loop
│   └── verify/                  # Stage 4 ADB install, launch, monkey smoke test & logcat crash checker
├── fixtures/Counter/            # Controlled Java Android app fixture for end-to-end round-trip verification
├── notebooks/repair.ipynb       # Resumable Google Colab GPU inference notebook + CCU cost estimator
├── manifests/                   # Verifiable F-Droid provenance (apps.csv, fdroid_candidates.json, pilots.json, toolchain.json)
├── results/                     # Experiment run ledger (runs.csv), baseline summaries, C/D JSONL queues
├── tests/                       # Pytest suite (overloads, anti-cheating, deterministic replay, behavior failure)
├── PROGRESS.md                  # Detailed phase-by-phase engineering & experimental log
└── LICENSE                      # MIT License
```

---

## Ethical Scope

ReDexter is developed strictly for **legacy source recovery, software archaeology, and clean-room academic decompilation research**. All benchmark evaluations use publicly licensed open-source F-Droid applications with verifiable provenance. Native C/C++ (`.so`) reconstruction and DRM/anti-tamper circumvention are explicitly out of scope.

---

## License

Released under the [MIT License](../../LICENSE).
