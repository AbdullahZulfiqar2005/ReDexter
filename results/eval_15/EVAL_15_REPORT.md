# ReDexter — 15-App Held-Out Evaluation Report (`v0.1-eval-freeze`)

**Protocol Freeze Tag:** `v0.1-eval-freeze` (`1f6635e`)  
**Model (Pinned):** `Qwen/Qwen2.5-Coder-7B-Instruct@c03e6d358207e414f1eca0bb1891e29f1db0e242`  
**Compute:** Google Colab `Tesla T4` (`NF4`, `do_sample=False`, `max_input=8192`, `max_output=2048`) via zero-browser `--colab-cli`  
**Total GPU Calls:** `165` (`C = 78`, `D = 87`) | **Wall Time:** `1h 13m 21s` | **Total Cost:** **`1.68 CCU`** (`396.51 → 394.83`, `$0` API cost)  
**Shared Budget:** `max_attempts_per_method = 3`, `max_proposals_per_app = 12`, `max_wall_seconds = 1800`

---

## 1. Headline Counts (`enrolled = 15`, all failures kept in denominator)

| Condition | Whole-APK Assembled | Reached `javac` | Method Patches Accepted | Total Tokens (`in` + `out`) | Oversized Skips |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **A — Raw JADX Export** | `0 / 15` (`0.0%`) | `0 / 15` | — | `0` | — |
| **B — Deterministic Stages 1–2** | `0 / 15` (`0.0%`) | **`8 / 15` (`53.3%`)** | — | `0` | — |
| **C — Java-Only Repair** | `0 / 15` (`0.0%`) | `8 / 15` | **`18 / 78` (`23.1%`)** | `82,852` (`63,386` + `19,466`) | `0` |
| **D — Java + Aligned Smali** | `0 / 15` (`0.0%`) | `8 / 15` | **`17 / 87` (`19.5%`)** | `207,024` (`183,866` + `23,158`) | `0` |

- **Paired Whole-APK Outcome (`C` vs `D`):** `both = 0`, `only_C = 0`, `only_D = 0`, `neither = 15`, `pending = 0` (`D-only − C-only = 0.0 pp`).
- **Per-App Method Patch Comparison (on `8` `javac`-reaching apps):** `D > C = 0`, `C > D = 1` (`diary`: `1/3` vs `0/12`), `tie = 7`.

---

## 2. Per-App Held-Out Breakdown (`manifests/eval_15.json`)

| # | App ID | Package | Cond. A | Cond. B Stage (`errors`) | Cond. C Patches (`tokens`) | Cond. D Patches (`tokens`) |
| :-: | :--- | :--- | :---: | :--- | :---: | :---: |
| 1 | `rpn` | `com.ath0.rpn` | FAIL | `processDebugResources` | blocked | blocked |
| 2 | `suntimeswidget` | `com.forrestguice.suntimeswidget` | FAIL | `processDebugResources` | blocked | blocked |
| 3 | `gurgle` | `org.billthefarmer.gurgle` | FAIL | `javac` (`100`) | `3 / 12` (`9,559`) | `3 / 12` (`17,189`) |
| 4 | `org_solovyev_android_calculator` | `org.solovyev.android.calculator` | FAIL | `processDebugResources` | blocked | blocked |
| 5 | `currency` | `org.billthefarmer.currency` | FAIL | `javac` (`84`) | **`10 / 12`** (`16,829`) | **`10 / 12`** (`45,194`) |
| 6 | `diary` | `org.billthefarmer.diary` | FAIL | `javac` (`100`) | `1 / 3` (`3,532`) | `0 / 12` (`33,361`) |
| 7 | `editor` | `org.billthefarmer.editor` | FAIL | `javac` (`47`) | `0 / 12` (`19,232`) | `0 / 12` (`44,943`) |
| 8 | `siggen` | `org.billthefarmer.siggen` | FAIL | `javac` (`16`) | `1 / 12` (`9,669`) | `1 / 12` (`21,176`) |
| 9 | `activitydiary` | `de.rampro.activitydiary` | FAIL | `javac` (`100`) | `0 / 12` (`14,359`) | `0 / 12` (`27,207`) |
| 10 | `privacyfriendlyintervaltimer` | `org.secuso.privacyfriendlyintervaltimer` | FAIL | `processDebugResources` | blocked | blocked |
| 11 | `privacyfriendlytapemeasure` | `org.secuso.privacyfriendlytapemeasure` | FAIL | `javac` (`100`) | `0 / 12` (`6,550`) | `0 / 12` (`9,936`) |
| 12 | `it_feio_android_omninotes_foss` | `it.feio.android.omninotes.foss` | FAIL | `processDebugResources` | blocked | blocked |
| 13 | `notes` | `org.billthefarmer.notes` | FAIL | `processDebugResources` | blocked | blocked |
| 14 | `privacyfriendlynotes` | `org.secuso.privacyfriendlynotes` | FAIL | `javac` (`16`) | **`3 / 3`** (`3,122`) | **`3 / 3`** (`8,018`) |
| 15 | `vanilla` | `ch.blinkenlights.android.vanilla` | FAIL | `processDebugResources` | blocked | blocked |

---

## 3. Key Scientific Takeaways for the Paper

1. **Deterministic Build Stabilization Is the Primary Multiplier:** Raw JADX fails on `15/15` (`100%`) before reaching Java compilation. Our 7 deterministic rules (library fingerprinting, Apktool `.9.png` + `styles.xml` restoration, float sanitization, AAR-aware `<attr>` deduplication, and D8 `j$/` desugaring) bring **`8/15` (`53.3%`) unseen apps** cleanly to `javac` at zero inference cost.
2. **Transparent Negative Result on Zero-Shot Raw Smali for a 7B Coder:** Once deterministic build issues, compiler feedback, and repair budgets are controlled, appending raw aligned Dalvik Smali to `Qwen2.5-Coder-7B-Instruct` **did not improve** whole-APK reconstruction (`0/15` vs `0/15`) or method patch acceptance (`19.5%` vs `23.1%`) on held-out apps, while increasing input tokens by **2.9×** (`183,866` vs `63,386`).
3. **Why Method-Level Repair Alone Hits a Ceiling (`budget=12`):** Apps like `currency` achieved **`10/12` (`83.3%`)** valid patch acceptance in both arms before exhausting the fixed 12-proposal cap (with 84 initial errors), while `privacyfriendlynotes` fixed `3/3` repairable methods (`100%`) before hitting non-method/unaligned errors.
4. **Pilot vs. Held-Out Generalization Gap:** Pilot apps showed a Smali acceptance advantage (`63.6%` vs `35.0%` + `unitconverterultimate` full rebuild & `100%` emulator UI match), whereas held-out apps showed no zero-shot Smali gain — motivating **Smali-specific fine-tuning (LoRA)** or **structured Smali-to-IR summarization** as the clear next research direction.
