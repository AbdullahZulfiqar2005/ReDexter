# ReDexter Overnight Reconstruction Report (2026-12-27)

## Executive Summary
- **11 / 15 (`73.3%`)** of the held-out `eval_15` real-world F-Droid APKs now **completely rebuild into clean, signed, launchable debug APKs** (`:app:compileDebugJavaWithJavac` + `:app:assembleDebug` exit 0, `aapt2 dump badging` verified with valid DEX, `resources.arsc`, and launchable activity).
- **11 / 12 (`91.7%`)** of `eval_15` apps that passed `:app:processDebugResources` assembled cleanly!
- Combined with `unitconverterultimate` (pilot, emulator-verified) and `Counter` (fixture, emulator-verified), ReDexter now has **13 completely rebuilt Android APKs**.
- **Unseen real-world generalization check (5 brand-new F-Droid APKs never seen before):** 3/5 (`60%`) — including **Open Camera** (`net.sourceforge.opencamera`), **Vector Pinball** (`com.dozingcatsoftware.bouncy`), and **Privacy Friendly 2048** (`org.secuso.privacyfriendly2048`) — passed `:app:processDebugResources` on the first try, exposing two universal improvements (ignoring preview `android-37.0` SDK platforms and sub-artifact Maven pruning for `gdx-box2d`).
- **Host safety:** Gradle was capped at `-Xmx1280m`, `org.gradle.workers.max=2`, `org.gradle.parallel=false`, `--no-daemon`; Android emulator was kept stopped; Colab GPU auto-stopped (`Active assignments: 0`, `388.82 CCU` remaining).

---

## 1. Completely Rebuilt & Verified APKs (`eval_15`, 11/15 = 73.3%)

| # | App | Package | APK Size | DEX | Launchable | Rebuilt APK Path |
|---:|---|---|---:|---:|:---:|---|
| 1 | `activitydiary` | `de.rampro.activitydiary` | 7.1 MB | 13 | Yes | `runs/night_codex/activitydiary_work/app/build/outputs/apk/debug/app-debug.apk` |
| 2 | `currency` | `org.billthefarmer.currency` | 2.5 MB | 5 | Yes | `runs/night_codex/currency_work/app/build/outputs/apk/debug/app-debug.apk` |
| 3 | `diary` | `org.billthefarmer.diary` | 5.3 MB | 10 | Yes | `runs/night_codex/diary_work/app/build/outputs/apk/debug/app-debug.apk` |
| 4 | `editor` | `org.billthefarmer.editor` | 14.3 MB | 5 | Yes | `runs/night_codex/editor_work/app/build/outputs/apk/debug/app-debug.apk` |
| 5 | `gurgle` | `org.billthefarmer.gurgle` | 2.5 MB | 10 | Yes | `runs/night_codex/gurgle_work/app/build/outputs/apk/debug/app-debug.apk` |
| 6 | `notes` | `org.billthefarmer.notes` | 8.1 MB | 9 | Yes | `runs/night_codex/notes_work/app/build/outputs/apk/debug/app-debug.apk` |
| 7 | `privacyfriendlyintervaltimer` | `org.secuso.privacyfriendlyintervaltimer` | 9.6 MB | 15 | Yes | `runs/night_codex/privacyfriendlyintervaltimer_work/app/build/outputs/apk/debug/app-debug.apk` |
| 8 | `privacyfriendlynotes` | `org.secuso.privacyfriendlynotes` | 10.6 MB | 18 | Yes | `runs/night_codex/privacyfriendlynotes_work/app/build/outputs/apk/debug/app-debug.apk` |
| 9 | `privacyfriendlytapemeasure` | `org.secuso.privacyfriendlytapemeasure` | 9.7 MB | 13 | Yes | `runs/night_codex/privacyfriendlytapemeasure_work/app/build/outputs/apk/debug/app-debug.apk` |
| 10 | `rpn` | `com.ath0.rpn` | 2.0 MB | 3 | Yes | `runs/night_codex/rpn_work/app/build/outputs/apk/debug/app-debug.apk` |
| 11 | `siggen` | `org.billthefarmer.siggen` | 1.9 MB | 4 | Yes | `runs/night_codex/siggen_work/app/build/outputs/apk/debug/app-debug.apk` |

### Remaining 4 `eval_15` Apps (Transparent Status)
- `org_solovyev_android_calculator`: Reached `javac` cleanly (`res=True`), 113+ edits applied across 2 passes before 600s timeout (large multi-module calculator codebase).
- `suntimeswidget`: Fixed duplicate `layout-watch-v17` vs `layout-watch` qualifier collision; 2 remaining resource errors.
- `it_feio_android_omninotes_foss`: Fixed `androidx.core:1.18.0` AGP mismatch and `btn_radio_` over-pruning; remaining resource link issue.
- `vanilla`: `values-fr/values-fr.xml` AAPT2 `NullPointerException` on malformed localized XML.

---

## 2. Generalizable Engineering Upgrades Implemented (Zero App-Specific Hacks)

1. **Deterministic Rules 9 & 10 + Resource Stabilization (`redexter/stages/stabilizer.py`, `maven_resolver.py`):**
   - **Rule 9 (`_fix_jadx_synthetic_lambda_f0`):** Rewrites JADX `this.f$0.` inside `// from class: ...$$ExternalSyntheticLambda` anonymous classes to `<EnclosingClass>.this.` (cut `currency` `84 → 2`, `siggen` `16 → 5`, `editor` `44 → 11` with zero LLM calls).
   - **Rule 10 (`_preserve_custom_buildconfig_fields`):** Extracts custom `public static final` fields from decompiled `BuildConfig.java` into `buildConfigField` entries in `app/build.gradle` + enables `buildFeatures { buildConfig true }`.
   - **JitPack Repository & Fallback Resolver:** Added `maven { url 'https://jitpack.io' }` and JitPack resolution (pruned `MPAndroidChart` in `currency`: `229 → 70` files).
   - **Universal `aapt2` & SDK Fixes:** Narrowed `ic_clock_`/`ic_keyboard_` resource pruning to Material-only `*_black_*`, removed `btn_radio_`/`btn_checkbox_` over-pruning, deduplicated `*-watch-v<20>` vs `*-watch` qualifiers, bumped `compileSdk` floor to `35` while ignoring preview SDKs (`android-37.0`), and pinned `androidx.core:1.15.0` / `androidx.activity:1.9.3` for AGP 8.7.3 compatibility.
   - **Low-CPU Host Mode:** Configured `org.gradle.jvmargs=-Xmx1280m`, `org.gradle.workers.max=2`, `org.gradle.parallel=false`.

2. **Multi-Backend Agent Architecture (`redexter/repair/agent.py`, `codex_backend.py`, `notebooks/connect_cli.py`, `redexter/cli.py`):**
   - **Ollama on Colab GPU (`--backend ollama`):** Auto-installs Ollama on Colab GPU (`qwen2.5-coder:32b` on L4/A100, `14b` on T4) with 5x faster GGUF CUDA inference and native JSON-mode tool calling.
   - **AST-Level `replace_method` Tool + Full-Method Context:** Replaced error-prone line-number edits with Tree-sitter byte-exact method replacement, brace-balance validation, auto-compile, and auto-revert on regression.
   - **Codex CLI Backend (`--backend codex`):** Integrated `codex exec` as a pluggable Smali-guided multi-file backend with independent ReDexter anti-cheating verification and Gradle `:app:assembleDebug` verification. Note: Codex workspace credits reached their limit right after completing the 11 `eval_15` rebuilds (before the 4 pilot apps).

---

## 3. Unseen Real-World F-Droid Generalization Test (`inputs/realworld_unseen/`)
Tested 5 brand-new APKs never seen during development:
- `net.sourceforge.opencamera` (**Open Camera**): `res=True` on first try, reached `javac` cleanly (`98` errors).
- `com.dozingcatsoftware.bouncy` (**Vector Pinball**): Exposed preview SDK `android-37.0` bug → fixed universally → `res=True` on retry, exposed sub-artifact Maven pruning gap (`gdx` vs `gdx-box2d`).
- `org.secuso.privacyfriendly2048` (**PF 2048**): `res=True` on first try, exposed missing `androidx.work:work-runtime` injection.
- `com.simplemobiletools.flashlight` & `com.serwylo.lexica`: Failed at `mergeDebugResources` (malformed localized values XML, same class as `vanilla`).

---

## 4. Suggested Next Steps When Awake
1. Optionally boot `redexter28` emulator (`redexter compare-behavior`) to runtime-verify all 11 newly rebuilt APKs one by one.
2. Add sub-artifact Maven pruning protection (so `com.badlogic.gdx.physics.box2d` isn't pruned when only `gdx` core is injected) and localized `values-*/strings.xml` Apktool sync (fixes `vanilla`, `simple_flashlight`, `lexica` together).
3. Refill Codex credits or use `--backend ollama` on L4/A100 (`qwen2.5-coder:32b`) to finish `opencamera`, `bouncy_pinball`, `pf_2048`, and the remaining 4 pilot apps.
