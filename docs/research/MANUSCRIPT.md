# Checked updates to partial views of Android bytecode

*Working manuscript · 2 January 2027. This draft describes existing evidence. The paired study and the participant study are proposals.*

## Abstract

Maintainers working with an authorized Android package may need to modify a small region of code even when decompilation of the surrounding method is incomplete. We describe ReDexter, which displays a partial view of Smali, retains its source bytes and checks requested changes before exporting the updated text. We examine source preservation, assembly and target verification as distinct outcomes. In a 25-application build experiment, 21 requested changes reached signed packages with verified payloads. Only one application passed strict comparison with all controls. A follow-up reproduced field-initializer omissions in direct assembly of 24 applications. In a separate five-application pilot, all unchanged exports survived strict rebuilding, while a predefined rule found a qualifying string in only one application. That change passed a compiled-target check. These findings identify two obstacles to evaluating partial editors, namely target availability and differences introduced by assembly. The pilots do not establish behavioral equivalence or a human performance advantage.

## 1. Problem and scope

Suppose a maintainer can identify one display string in a method with exception handlers and unsupported calls. Recovering a complete Java project imposes obligations unrelated to that change. Direct assembly editing avoids that burden, while requiring the maintainer to understand source locations and encodings. Our question is whether a readable view can constrain the change and expose evidence sufficient to review it.

Existing work already provides [Dalvik lifting](https://arxiv.org/abs/1205.3576), [source-level patching](https://github.com/DexPatcher/dexpatcher-gradle) and [selective method recompilation](https://github.com/lucasbaizer-archive/apkSpy). We study the boundary between what the editor can display and what it can update with an independently checkable effect. The [related-work review](LITERATURE_REVIEW.md) situates this question in partial recovery and view-update research.

## 2. Design

Let S be the original disassembled text, R its renderer and U a partial function of S and the edited view V. For unchanged input the required identity is `U(S, R(S)) = S`. For accepted edits the renderer must recover the requested view after documented formatting normalization. The implementation keeps the original source and derives editable ranges again during compilation. For ordinary field changes it copies all bytes between replacements. A bounded arithmetic extension can replace an instruction or expand a return site into several instructions.

The export check and the APK check observe different representations. We compare Smali source first, then assemble the selected DEX partitions, sign a new package, compare payloads, and inspect the disassembly again. Device observations require a separate experiment. These distinctions limit the interpretation of a successful update to what was measured.

## 3. Observations

The [25-app experiment](../../benchmarks/phase8/RESULTS.md) and [assembler diagnosis](../../benchmarks/phase9/RESULTS.md) illustrate attribution. Direct rebuilding omitted 532 field initializers across 248 files in 24 apps. The diagnosis accounts for differences in the direct controls. It does not independently verify every edited output or establish that the omissions are harmless on a device.

The [five-app pilot](../../benchmarks/phase17/README.md) used a different compiler, sample and target rule. The first harness reused a directory and blocked all no-op assemblies. A separately recorded repair isolated the paths. In the corrected run the single qualifying request passed and an incorrect alternative failed its target check. Four cases had no target. Counting only the accepted request would conceal the principal limitation observed in this sample.

An [owned calculation](../rsmali/README.md#phase-16--editing-arithmetic-in-a-verified-method) survived expression replacement and insertion through DEX assembly. No eligible arithmetic methods occurred in 120 package-path-matched methods in the five-app pilot. The namespace heuristic missed one application entirely. These results justify reporting a fixture demonstration and a separate coverage limitation.

## 4. Threats and next comparison

The pilots use different tool revisions, developer-selected tasks and restricted samples. The direct and edited variants share assembly tooling. A separate checker can confirm saved files while still inheriting limitations of the disassembler. An untouched Smali export alone says little about a modified feature. No controlled human study establishes that the output is easier to use. See the [proposed paired protocol](STUDY_DESIGN.md) for the next independent comparison. Add its results only after the protocol, tool versions, exceptions and analysis are frozen and executed.
