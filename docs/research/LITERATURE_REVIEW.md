# ReDexter in the literature

**Phase 18 · 2 January 2027** · [Briefing](README.md) · [Study design](STUDY_DESIGN.md) · [Sources for the manuscript](references.bib)

## Decision

Study **how much of a requested change can be made safely when only part of a method is understood**. Define safety narrowly as preserving bytes outside an independently specified edit region and satisfying the selected behavior checks. A local assignment can still affect the whole program.

The broad ideas have strong precedents. Android tools already lift DEX to typed representations, edit selected methods, assemble Smali, and check rebuilt behavior. Research on bidirectional transformations already describes consistency between a source and a view. A defensible contribution could be the design and measured trade-off of a *partial* update operation over original Smali, with explicit refusals, exact source evidence and separate Android outcomes. Establishing an advantage requires a comparison.

## What actually happens in ReDexter

1. [Parsing](../../redexter/rsmali/parser.py) retains source bytes and recognizes a limited instruction grammar. The integer verifier intersects defined registers at joins and checks encoding constraints. This is a subset check.
2. [Views](../../redexter/rsmali/view.py) display verified instructions, projected expressions or raw Smali. [String mapping](../../redexter/rsmali/partial.py) can expose a unique literal inside an otherwise unsupported body. [Projection](../../redexter/rsmali/projection.py) also checks that folding retains the mapped fields.
3. [Compilation](../../redexter/rsmali/edits.py) derives the permitted edits again from the original. It splices replacements into the saved bytes and renders the reparsed output for comparison. [Phase 16](../../redexter/rsmali/arithmetic.py) adds narrowly defined expression changes and insertions. The original source is required. A standalone RSmali file lacks the information to recreate an APK.
4. [Packaging](../../redexter/apk_worker.py) is a separate operation. Incremental rebuilds reassemble touched partitions and compare reused DEX hashes. A signature check validates the rebuilt artifact under its new test key. A different signing identity can affect runtime behavior.

## Closest working alternatives

These are capabilities documented by the developers. No head-to-head performance experiment was run in Phase 18.

| System | Overlap with ReDexter | Fair comparison |
|---|---|---|
| [smali and baksmali](https://github.com/google/smali) and [Apktool](https://apktool.org/) | Editable assembly and APK decode/build are established. Hand editing one token can preserve every other source byte. | Primary baseline. Give both paths the same disassembly, assembler and signing process. Test Apktool's resource pipeline separately. |
| [Dalvikus](https://github.com/loerting/dalvikus) | An integrated editor already helps people navigate, edit and rebuild Smali. | A stronger usability control than a plain text editor. Record search, navigation and diagnostics available in both conditions. |
| [apkSpy](https://github.com/lucasbaizer-archive/apkSpy) | The archived JADX fork describes Java editing and recompilation of individual methods. This directly challenges priority for selective higher-level edits. | Check whether the archived tool can run on the frozen toolchain. Record setup failures separately from rejected tasks. |
| [DexPatcher](https://github.com/DexPatcher/dexpatcher-gradle) and its [patcher](https://github.com/DexPatcher/dexpatcher-tool) | Source-level patches can change existing applications without recovering all original Java source. | Compare a fixed behavior change. Report extra patch code, tool setup, time and untouched classes. Source-byte equality requires a common source representation. |
| [REapk](https://github.com/JRBusiness/REapk) | Its documentation describes rewriting DEX, replacing method bodies and round-trip checks. Direct DEX writers are relevant when preserving compiled artifacts. | Check semantic targets and disassembled differences. Independently reproduce any preservation claim before quoting it as a result. |
| [Soot](https://github.com/soot-oss/soot) with [Dexpler](https://arxiv.org/abs/1205.3576) | Dalvik lifting into typed three-address Jimple predates RSmali. Soot supports program analysis and transformation. | Use an equivalent scripted transformation for automation. Measure changes caused by regeneration with a no-edit control. |
| [JADX](https://github.com/skylot/jadx) | DEX-to-Java views, navigation and Gradle export. The authors explicitly describe incomplete recovery. | Give the manual Smali arm a JADX reference view. A Gradle export alone is insufficient evidence of an installed edit. |
| [Amber](https://github.com/edengilbertus/amber) | Lifts DEX, constructs SSA, emits Java, partitions dependencies and synthesizes a Gradle project. Its README distinguishes a Java compilation check from full assembly. | Relevant to ReDexter’s earlier Java objective. For a full-source experiment report generation, compilation, assembly and device results separately. No inference about model use or general success from a smoke test. |
| [dex2jar](https://github.com/pxb1988/dex2jar) | DEX translation and JVM tooling make another path to inspecting and transforming Android code. | Record conversion failures separately. A JVM class or JAR alone does not complete the requested APK change. |

**Which comparison matters most?** If manual Smali plus JADX yields the same exact output faster and with fewer mistakes, ReDexter has no demonstrated usability advantage. Its refusal diagnostics or audit evidence may still be useful. Test those independently.

## Research that changes the experiment

### 1. Incomplete recovery is common and denominators matter

The [SANER 2021 Android study](https://www.ida.liu.se/~ulfka17/papers/SANER2021.pdf) reports a low average method failure rate for JADX alongside complete method recovery for only 21% of its Google Play sample. Its endpoint is source recovery. Applying that percentage to rebuilds would be misleading. Report classes, methods, tasks, APKs and project families separately.

[Java Decompiler Diversity](https://arxiv.org/abs/2005.11315) studies complementary decompilers and combines fragments. This is relevant to the archived Java route. Recovering more methods, generating compilable Java, and preserving the observed behavior of edited apps require different tests. [DecLLM at ISSTA 2025](https://conf.researchr.org/details/issta-2025/issta-2025-papers/80/DecLLM-LLM-Augmented-Recompilable-Decompilation-for-Enabling-Programmatic-Use-of-Dec) studies recompilability with model assistance in another setting. Its results do not estimate Android success.

### 2. Rebuilding and observing behavior already have precedent

The [IEEE Access comparison of Android reverse-engineering tools](https://doi.org/10.1109/ACCESS.2018.2808340) evaluates Apktool, dex2jar and Soot through execution and event-based observations. ReDexter can add a more specific question about whether an *intended difference* appears while named controls remain unchanged. A test that merely compares two launches can miss both a wrong edit and a no-op.

[AndroLog](https://jordansamhi.com/static/files/papers/androlog.pdf) uses Soot to instrument Android apps and collect coverage. Its instrumentation workflow illustrates why successful insertion and execution of changed code are separate endpoints. If the selected path never executes, report missing observation even when the APK installs.

### 3. Preservation already has a vocabulary

[Three Complementary Approaches to Bidirectional Programming](https://www.cs.cornell.edu/~jnfoster/papers/complementary-ssgip12.pdf) describes consistency laws for views and updates. [OpenRewrite's lossless semantic trees](https://docs.openrewrite.org/concepts-and-explanations/lossless-semantic-trees) show the importance of retaining source details during transformation. ReDexter uses saved source bytes, mapped ranges and a partial compiler. Use the following as testable properties, with no claim of a formal proof.

| Property | Check on original Smali S and requested view V |
|---|---|
| Unchanged view | Compile S with its own rendering. Require the exact original bytes, including line endings. Exercise the compiler even when the tree exporter would copy an untouched file. |
| Accepted update | If compilation succeeds, rendering the result must reproduce V after the documented newline and optional semicolon handling. |
| Locality | Compare against a separately authored edit region or expected output. Deriving the expected ranges from the compiler's patch list would make this circular. |
| Refusal | A stale map, ambiguous target or unsupported instruction change must be rejected without publishing a partial successful export. Test invalid and valid requests separately. |

These properties stop at the Smali boundary. Different DEX encodings, omitted defaults and environment-dependent behavior require their own evidence. ReDexter does not guarantee that reversing a changed expression restores every original spelling.

## Evidence that challenges our hypothesis

- [Phase 8](../../benchmarks/phase8/RESULTS.md) delivered 21 signed edits across 25 apps and one strict pass with controls. [Phase 9](../../benchmarks/phase9/RESULTS.md) found the direct assembler path already produced 532 omitted initializers in 24 apps. Keep strict failures visible. The four later repairs used a different compiler.
- [Phase 17](../../benchmarks/phase17/README.md) had five strict no-op passes and one completed request. Four missed the target rule. One APK contributed no methods under the package-path heuristic. The 120 matching methods contained zero eligible Phase 16 methods. The fixture proves an encoding works, while deployment reach remains open.
- [Phase 6](../../benchmarks/phase6/RESULTS.md) provides selected device examples. [Session timings](../../benchmarks/phase13_3/README.md) concern a single development app. Neither is a held-out human comparison.

## Search record and limits

Targeted narrative review, dated 2 January 2027. Sources included author PDFs, arXiv, publisher and conference records, upstream repositories and official tool documentation. Search phrases included `Dalvik Jimple Dexpler`, `Android reverse engineering tools behavior validation`, `editable Smali reversible IR`, `APK recompile individual methods`, `Android instrumentation repackaging`, `bidirectional programming GetPut PutGet` and `lossless source rewriting`. We retained systems with overlapping inputs, outputs, edit mechanisms or evaluation methods. Commercial feature parity, proprietary tools and unpublished systems were outside the search.

This review cannot establish firstness. Before submission, run backward and forward citation searches from Dexpler, the IEEE comparison and the SANER paper. Search ACM DL, IEEE Xplore and DBLP for newer work, log inclusion decisions and archive exact tool revisions. Mark repository features as documented until reproduced. A tool that provides the same guarantees would shift the contribution toward an empirical replication or comparative study.
