# ReDexter — Implementation Progress & Verified 5-Pilot Report

**Project:** ReDexter — Smali-Guided Agentic Reconstruction of Buildable Android Applications  
**Goal:** Publishable research paper + reproducible high-impact open-source GitHub repository  
**Last Updated:** 2026-12-26

---

## Completed Milestones

| Phase | Scope | Status | Evidence / Artifacts |
| :--- | :--- | :--- | :--- |
| **Phase 0** | Toolchain & Workspace Setup (`JDK 21`, `JADX 1.5.7`, `Apktool 3.0.3`, `Android SDK`, `redexter28` AVD) | **Done** | [manifests/toolchain.json](file:///home/abdullah/Preparation/ReDexter/manifests/toolchain.json) |
| **Phase 1** | Controlled Fixture (`fixtures/Counter`) Full Round Trip + Emulator Verification | **Done** | `inputs/counter.apk` → `runs/counter/repaired_d/.../app-debug.apk` (**100% UI match, 0 crashes** on `redexter28`) |
| **Phase 2** | Deterministic Reconstruction Engine (Stages 0–2, Rules 1–6) | **Done** | [pruner.py](file:///home/abdullah/Preparation/ReDexter/redexter/stages/pruner.py), [stabilizer.py](file:///home/abdullah/Preparation/ReDexter/redexter/stages/stabilizer.py), [enums.py](file:///home/abdullah/Preparation/ReDexter/redexter/stages/enums.py) |
| **Phase 3** | Smali-Guided Repair Loop, Anti-Cheating Validator, Retry Feedback & Oversized Prompt Handling | **Done** | [loop.py](file:///home/abdullah/Preparation/ReDexter/redexter/repair/loop.py), [prompts.py](file:///home/abdullah/Preparation/ReDexter/redexter/repair/prompts.py), [validator.py](file:///home/abdullah/Preparation/ReDexter/redexter/repair/validator.py) |
| **Phase 4** | Automated Colab MCP GPU Bridge (`--colab-python`) & Resumable Batch Notebook (`notebooks/gpu.ipynb`) | **Done** | [redexter/colab.py](file:///home/abdullah/Preparation/ReDexter/redexter/colab.py), [notebooks/connect.py](file:///home/abdullah/Preparation/ReDexter/notebooks/connect.py), [notebooks/worker.py](file:///home/abdullah/Preparation/ReDexter/notebooks/worker.py), [notebooks/gpu.ipynb](file:///home/abdullah/Preparation/ReDexter/notebooks/gpu.ipynb) |
| **Phase 5** | Automated Stage 4 Emulator Behavior Comparison (`redexter28` / `emulator-5580`) | **Done** | [redexter/verify/behavior.py](file:///home/abdullah/Preparation/ReDexter/redexter/verify/behavior.py), [redexter/pipeline.py](file:///home/abdullah/Preparation/ReDexter/redexter/pipeline.py) |
| **Phase 6** | **Complete 5-App F-Droid Pilot Experiment (A vs. B vs. C vs. D + Emulator Verification)** | **Done** | [results/paired_pilot/comparison.json](file:///home/abdullah/Preparation/ReDexter/results/paired_pilot/comparison.json), [results/paired_pilot/summary.json](file:///home/abdullah/Preparation/ReDexter/results/paired_pilot/summary.json), [results/paired_pilot/runtime.json](file:///home/abdullah/Preparation/ReDexter/results/paired_pilot/runtime.json) |
| **Phase 7** | **Zero-Browser `--colab-cli` Bridge + Targeted Snippet Patch + Smali Compacting + `pNNN` Alignment + Rule 7 (`j$/`)** | **Done** | [notebooks/connect_cli.py](file:///home/abdullah/Preparation/ReDexter/notebooks/connect_cli.py), [prompts.py](file:///home/abdullah/Preparation/ReDexter/redexter/repair/prompts.py), [smali_aligner.py](file:///home/abdullah/Preparation/ReDexter/redexter/analysis/smali_aligner.py), [stabilizer.py](file:///home/abdullah/Preparation/ReDexter/redexter/stages/stabilizer.py) |
| **Phase 8** | **Frozen 15-App Held-Out Evaluation (`v0.1-eval-freeze`, 165 GPU calls, `1.68 CCU`)** | **Done** | [results/eval_15/EVAL_15_REPORT.md](file:///home/abdullah/Preparation/ReDexter/results/eval_15/EVAL_15_REPORT.md), [results/eval_15/comparison.json](file:///home/abdullah/Preparation/ReDexter/results/eval_15/comparison.json), [results/eval_15/summary.json](file:///home/abdullah/Preparation/ReDexter/results/eval_15/summary.json) |
| **Tests** | Automated Unit & Pipeline Tests | **15/15 PASS** | [tests/test_smali_alignment.py](file:///home/abdullah/Preparation/ReDexter/tests/test_smali_alignment.py), [tests/test_repair_loop.py](file:///home/abdullah/Preparation/ReDexter/tests/test_repair_loop.py), [tests/test_pipeline.py](file:///home/abdullah/Preparation/ReDexter/tests/test_pipeline.py) |

---

## Verified 5-Pilot Paired Comparison (`runs/paired/`, `enrolled = 5`, `pending = 0`)

- **Model (Pinned):** `Qwen/Qwen2.5-Coder-7B-Instruct@c03e6d358207e414f1eca0bb1891e29f1db0e242`
- **GPU & Decoding:** `Tesla T4`, `NF4` 4-bit quantization, `do_sample=False`, `max_input=8192`, `max_output=1024`
- **Shared Budget:** `max_attempts_per_method=3`, `max_proposals_per_app=12`, `max_wall_seconds=1800`
- **Emulator:** Dedicated disposable `redexter28` AVD on `emulator-5580`

| Pilot App | Category | Condition B (`stage`, `errors`) | Condition C (`Java-only`) | Condition D (`Java + Smali`) | `redexter28` Behavior Check |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **`unitconverterultimate`** | Converter | `javac` (`1` err, `2441→34` files) | **ASSEMBLED** (`1/1` patch, `763` tok) | **ASSEMBLED** (`1/1` patch, `1,247` tok) | **BOTH PASS** (`100%` UI overlap, `0` crashes) |
| **`notepad`** | Notes | `javac` (`18` errs, `1642→736` files) | `4/8` patches accepted (`10,594` tok) | `4/5` patches accepted (`20,854` tok) | Not assembled |
| **`opencalculator`** | Calculator | `javac` (`45` errs, `1472→1299` files) | `2/11` patches accepted (`28,922` tok) | `2/5` patches accepted (`37,458` tok; 3 oversized skips) | Not assembled |
| **`tsukanov_counter`** | Counter | `javac` (`94` errs, R8-minified) | `0/0` (no aligned failing method) | `0/0` (no aligned failing method) | Not assembled |
| **`deskclock`** | Timer | `processDebugResources` (AGP 9.1 / API 37) | Blocked before repair | Blocked before repair | Not assembled |

### Paired Summary Counts (`enrolled = 5`, all failures kept in denominator)
- **Raw Export (Condition A):** `0 / 5` assembled
- **Deterministic Stabilization (Condition B):** `0 / 5` assembled (`4 / 5` reached `javac`)
- **APK Assembly (`C` vs `D`):** `both = 1`, `only_C = 0`, `only_D = 0`, `neither = 4`, `pending = 0`
- **Emulator Launch & UI Check (`redexter28`):** `both = 1`, `only_C = 0`, `only_D = 0`, `neither = 4`, `pending = 0`

### Key Empirical Findings (Pilot Cohort)
1. **Higher Patch Acceptance Rate with Smali:** Across all 31 journaled GPU responses (`C=20`, `D=11`), Condition D achieved a **63.6% proposal acceptance rate (`7/11`)** vs. Condition C's **35.0% (`7/20`)**, with **6× fewer output tokens** (`2,266` vs. `13,587`).
2. **Smali Context-Window Trade-off:** Verbose Dalvik Smali doubled input token usage (`57,293` vs. `26,692`) and caused **4 oversized prompt skips** (`>8,192` tokens) on large methods in `opencalculator` and `notepad`.
3. **Compile-Clean Subtle Semantics:** On `unitconverterultimate` (`ConversionPresenter.toGasMark`), both C and D compiled cleanly and passed launch + UI checks (`100%` overlap, `0` crashes), while initializing `d2 = 0.0d` in the `< 275°F` branch instead of `d3 - d4` — reinforcing why targeted numeric/UI checks are needed in the held-out evaluation.
4. **Remaining Blockers & Limitations:**
   - `deskclock` requires AGP 9.1+ for `androidx.core:1.19.1` (API 37).
   - `tsukanov_counter` is R8-minified, preventing Java-to-Smali name alignment when JADX deobfuscation is enabled.
   - `opencalculator` and `notepad` accepted 2 and 4 method patches respectively but still had remaining non-method / unaligned / oversized-method errors.

---

## Single-Command Reproducible Workflows

```bash
# Paired 5-pilot Java-only vs. Java+Smali experiment (live Colab MCP GPU + redexter28 emulator)
.venv/bin/redexter compare \
  --manifest manifests/pilots.json \
  --out runs/paired \
  --colab-python /home/abdullah/.cache/uv/archive-v0/FytNjkHqZ-FYBJ4g/bin/python \
  --verify-emulator

# Single-APK reconstruction (Condition D)
.venv/bin/redexter reconstruct \
  --apk inputs/unitconverterultimate.apk \
  --out runs/single-new \
  --colab-python /home/abdullah/.cache/uv/archive-v0/FytNjkHqZ-FYBJ4g/bin/python \
  --verify-emulator

# Replay a downloaded Colab batch without live MCP
.venv/bin/redexter compare \
  --manifest manifests/pilots.json \
  --out runs/paired \
  --responses /path/to/responses.jsonl \
  --verify-emulator
```
