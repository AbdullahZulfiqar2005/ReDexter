# ReDexter research notes

**[Phase 18 briefing](README.md)** · [Manuscript draft](MANUSCRIPT.md) · [Related work](LITERATURE_REVIEW.md) · [Proposed study](STUDY_DESIGN.md) · [Proposal](PROPOSAL.pdf)

**[Phases 16 and 17](../../benchmarks/phase17/README.md)** · Five exact exports and strict no-op rebuilds, one eligible and successful string edit, no device observations. The arithmetic fixture passed assembly, but no Phase 16 candidates were found in 120 namespace-matched methods. See the [paper plan](PAPER_PLAN.md) for claims and missing evidence.

**[Phases 13.3–15](../../benchmarks/phase13_3/README.md)** · Six consecutive signed edits passed partition checks without cross-edit carryover. Two of three warm runs on the final packaging path were below 30 seconds. The 108-line reduction is a size observation. A human comprehension study and device checks remain open.

**[Phase 13.2](../../benchmarks/phase13_2/README.md)** · A 65-class targeted rebuild passed scoped comparison and reused 13 untouched DEX files. Keep this separate from full-app strict evidence. The first inspection launch timed out before the successful retry.

**[Phase 13](../../benchmarks/phase13/README.md)** · A single paired no-edit development run saved 852.48 seconds. The 14 rebuilt DEX hashes matched across runs. No inference about edited workload latency, device behavior or other APKs follows from this pair.

**[Phase 12 expression follow-up](../../benchmarks/phase12/README.md#second-pass--expression-recovery)** · Two private builds passed their partition-level checks. The factory pattern was developed on the inspected class. Evaluate unseen Kotlin examples before making broader claims.

**[Phase 12](../../benchmarks/phase12/README.md)** · Seven selected classes showed fewer visible jumps and no-op instructions. Include a comprehension task before claiming improved human readability. Field Trip timing measures a small workload only.

**[Phase 11](../../benchmarks/phase11/README.md)** · Two fixture operands survived DEX assembly. An independent disassembly attributed the 15 F-Droid file differences to 29 omitted field initializers. This single-app diagnosis adds no runtime passes to the earlier cohorts.

**[Phase 9 diagnosis](../../benchmarks/phase9/RESULTS.md)** · All 25 direct rebuilds matched the saved DEX hashes. Removed field initializers explain all 24 direct structural failures. The apostrophe fix recovered four blocked string edits in a separate trial. All four compiled target checks passed, all four strict checks failed and Android behavior remains untested.

**[Phase 8 protocol](../../benchmarks/phase8/README.md)** · [Antigravity instructions](../../benchmarks/phase8/ANTIGRAVITY.md). The complete rerun at `f2aaaa9` produced 21 verified signed edits across 25 enrolled apps. One passed strict comparison with all controls. Android behavior remains untested.

## Current research direction · reversible Smali editing

The primary question is how often a predefined change can be expressed, exported without unrelated changes and confirmed through Android behavior. The unit of analysis is a requested edit within an app. Report app-level rebuilds and method readability separately.

[Field Trip](../rsmali/FIELD_TRIP.md) demonstrated a controlled edit. [River Ferry](../../benchmarks/RESULTS.md) separated package, assembler and editor effects. Its blocked 64-bit target illustrates that high preservation can coexist with low edit coverage. A wrong-but-running APK establishes the need for task-specific checks. The [replay](../../benchmarks/river-ferry-results.json) also shows that a different DEX hash warrants investigation before assigning a semantic failure.

## 31 December 2026 · Android 11 comparison

The [hosted comparison](../../benchmarks/phase6/RESULTS.md) exercised six known app tasks on fresh emulators. All 24 app controls and six intended edits met their UI expectations. The wrong formatter displayed x0 and failed the positive expectation. Of 31 cases, all matched the archived DEX and non-signature ZIP inventories. Re-signing limits inference about exact previously built APKs and signature-dependent behavior.

Private software emulation stopped before testing the archived APKs. Three recovered setup checkpoints each contained zero observations. Exclude these attempts from app-level success and failure counts.

The [Phase 7 checker](../../benchmarks/phase7/README.md) scored 92 UI observations independently of the driver. Workers retained no public raw UI data. Published summaries support aggregate checks, not third-party reanalysis of raw screens. Clean Timer passed its targeted UI check despite failing strict re-disassembly. This motivates measuring preservation and task behavior separately. No earlier first-pass failure is recoded as a success. Future generalization work must predeclare a separate cohort, scoring rules and the allowed human review budget.

## 31 December 2026 · Reviewed edits after discovery

[Phase 5](../../benchmarks/phase5/RESULTS.md) tested three selected failures after inspecting their compiled context. Two required revised method identities. One required distinguishing three empty strings in a single method. All three reviewed targets produced signed edits and passed strict comparison. The direct-to-edited disassembly differed only at the planned literal in each case. The separate wrong edit also built.

This is evidence for feasibility after review. The selection and inspection rule out interpreting 3/3 as an unseen-app estimate. Retain all first-attempt failures and count review effort separately in future trials. The next question is whether a device oracle accepts the intended behaviors and rejects the wrong formatter. No device evidence was available in this run.

## 31 December 2026 · Target discovery

[Phase 4](../../benchmarks/phase4/README.md) isolated string location from editing. Among two previously unresolved targets, both had one eligible exact literal. One was in the same class under a different method name. One was in another class. Nearby calls supported formatting and positive-button interpretations. A known control matched and all three repeated empty literals in the requested handler stayed blocked. The APKs were disassembled only.

These four cases were chosen using previous observations. The results cannot measure precision or recall. A future study should use blinded ground truth, include absent and misleading literals, and record incorrect selections, abstentions, verified edits and behavior separately. Preserve the original source-based failures.

## 31 December 2026 · Partial string follow-up

The [registered comparison](../../benchmarks/phase3/README.md) relaxed whole-method translation only for mapped unique string operands. On five development apps the [follow-up](../../benchmarks/phase3/RESULTS.md) raised strict edit passes from 0/5 to 2/5. Three signed builds differed from direct disassembly by only the requested literal. Clean Timer retained a strict failure. Fully readable methods stayed constant. Newly exposed methods were concentrated in one app. The wrong control and all device checks remain unobserved.

The additional Signboard task failed because the selected method identity was absent. An exact literal in another class cannot establish the source relationship. Future experiments should score target discovery separately from literal editing. Predeclare candidate review criteria, count false matches and keep missing identities in the denominator. Android behavior and transfer beyond this selected sample remain open.

## 31 December 2026 · Colab trials

**Phase 1, owned controls.** [Two fixtures](../../PROGRESS.md) produced two exact no-op exports and three builds from four requested edits. A 64-bit fee edit was blocked. A separate wrong-price control built. Earlier device observations belong to different runs.

**Phase 2, external pilot.** We committed [five source-derived string tasks](../../benchmarks/phase2/protocol.json) at `da9c5a9` before running the unchanged compiler. [First results](../../benchmarks/phase2/RESULTS.md) cover 26 records. All five no-op exports were exact. All signed no-op DEX files matched direct assembly. Four passed strict re-disassembly. None matched the original DEX bytes. Clean Timer lost 14 explicit field defaults through both paths. All five requested edits and the one negative were blocked. Neither Colab run had usable virtualization. Runtime behavior is unknown.

**Interpretation.** The first obstacles were an absent compiled method name in one target, unsupported signatures in two and unsupported casts in two. One cast case also had three identical literals. A blocked result can reflect source identity, language coverage or ambiguity. Counting signed APKs alone hides these distinctions.

**Phase 2 research question, followed up above.** Does a checked single-literal edit inside a partially understood method improve task completion over the frozen whole-method requirement without changing unrelated bytes? Predeclare unique and ambiguous sites, missing targets and wrong-but-valid controls. Measure successful exports, strict builds and observed task outcomes separately. Retain direct assembly as a control and preserve first failures. Use the pilot for development only.

**Limits.** Five deliberately selected single-DEX projects and only string tasks cannot establish a general success rate. The largest app dominates method totals. The owned and external tasks differ, so the counts do not estimate a causal effect. No model comparison or user study was performed. Follow the [next evaluation plan](../../benchmarks/NEXT.md) for an untouched cohort.

## Historical Java reconstruction study


## Question and method

Can compiler feedback and method-aligned Smali help recover buildable, behaviorally faithful Java projects from authorized Android APKs? JADX exports Java and Gradle files. Apktool decodes resources and Smali. ReDexter reconstructs dependencies, manifests, resources and Java, matches methods by owner and descriptor, then compiles candidate repairs with validation and rollback. Colab runs the builds and records per-input hashes, logs, patches and artifacts.

The primary development outcome is a fresh assembly from an exported source ZIP with a verified APK. Resource processing, accepted edits and behavioral equivalence are separate outcomes. The 90% engineering target requires **23 of 25** clean builds.

## Evidence to date

| Experiment | Main finding |
|---|---|
| [Counter fixture and assisted demo](../legacy/README.md) | Counter aligned 9/9 methods and rebuilt. The separate assisted Expression Evaluator demo matched nine UI checks. |
| [Five-app paired pilot](../../results/paired_pilot/comparison.json) | Both Java-only and Java-plus-Smali repair assembled Unit Converter Ultimate and passed its emulator checks. Each arm assembled 1/5. |
| [Frozen 15-app study](../../results/eval_15/EVAL_15_REPORT.md) | Raw JADX, deterministic, Java-only and Java-plus-Smali arms each assembled 0/15. Stabilization brought 8/15 to javac. Java-only accepted 18/78 proposals using 82,852 tokens. Adding Smali accepted 17/87 using 207,024 tokens. No demonstrated whole-app advantage. |
| Development 1 | Qwen-assisted repair rebuilt SigGen, 1/25 (4%). Fourteen resource collisions, three Data Binding failures and seven repair stalls accounted for the rest. |
| Development 2 | Improved XML and dependency recovery cleared all 17 preflight cases. Antigravity-assisted repair rebuilt 2/12 completed apps. Quota interrupted the batch. Searches consumed 110/140 calls. |
| Development 3 | All 25 passed resources. Eight rebuilt (32%). On the same 12 completed in iteration 2, successes rose from 2 to 6 and calls fell from 140 to 70. |

Iteration 3 added Smali-guided cleanup and branch recovery, type and getter repairs, grouped rollback, search limits and resumable batches. RPN, Diary and Editor rebuilt without model calls. Currency, Unit Converter Ultimate, SigGen, Notes and Gurgle also rebuilt. Gurgle consumed 54 of 113 agent calls. An incorrect replacement field silently removed code in three apps, including a color-filter operation in Gurgle. Its build counts, but fidelity is compromised.

## Development 4

Tool validation, batch edits, bounded rollback, library recovery and an alternate JADX pass yielded **9/25 clean builds (36%)**, including all eight prior successes plus Bouncy Pinball. The 18 priority cases produced two builds and the seven regression checks all passed. Resources passed 25/25. Agent calls fell from 113 to 74, though seven blocked apps received no edit attempt. The second JADX pass ran ten times without a logged candidate compilation.

Gurgle’s exported source restored the API 29+ color filter. Three builds were flagged for removed calls, including explicit cleanup replaced with try-with-resources. No device verification ran. Five apps cleared the shared Kotlin enum diagnostic but remained blocked, four with the same worker override conflict. The cohort needs 14 more clean builds to reach 23/25.

## Interpretation and next experiment

Six of nine clean builds share the `org.billthefarmer` prefix (6/6 versus 3/19 elsewhere). Only 3/25 rebuilt without model calls. The prefix is a proxy for related apps, and the difference is descriptive. The [offline diagnostic analysis](../../scripts/diagnostic_overlap.py) found 182 distinct Java file and line locations with `??` and an illegal-expression diagnostic in 10/16 blocked apps after deterministic repair. Several errors can share one cause. Fixing syntax can also expose more errors.

The [25 apps](../../manifests/development_25.json) informed development. Multiple factors changed together, the model variant was unrecorded and no behavioral scenarios ran. Use this cohort for regression checks only.

After iteration 4, a synthetic Java case exposed a parser failure when several unknown types occupied the same block. ReDexter now parses those declarations together and infers each independently. Ambiguous assignments remain unresolved. The pilot includes this change. Its effect on real APK builds is unknown.

## Six-app transfer pilot

The [frozen sample](../../manifests/transfer_6.json) uses suggested F-Droid versions with source links, license metadata, standard APK filenames and SHA-256 hashes. Within each size band (0–2, 2–8, 8–30 MiB, upper bounds excluded), take the first two eligible packages ordered by SHA-256 of seed plus package name. Exclude known or repeated first two package segments, case insensitive. This does not guarantee unrelated developers or libraries.

**0/6 clean builds without a model.** All six attempts completed. LightNovelReader failed resource processing. Five apps failed Java compilation. In four of those, 479/542 final diagnostics pointed to 165 distinct lines containing `??`. In Bacon, React Native and SVG library paths accounted for 358/499 diagnostics. No behavior tests ran. The pilot used a different implementation and sample from development 4. It cannot isolate overfitting or estimate agent-assisted performance. Treat these cases as development data once they guide repairs.

Reserve a separate untouched sample for the paper. Freeze the implementation, budgets and model before running all four arms. Report paired clean builds, functional checks against original APKs, failures, calls, time and token costs. Do not pool overlapping samples or infer a model effect from development runs. Full run archives and the notebook remain private local artifacts under `runs/`.
