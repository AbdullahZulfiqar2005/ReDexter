# Phase 12 · Readable projections and stage timings

[Language guide](../../docs/rsmali/README.md) · [APK command](../../docs/rsmali/APK.md) · [Regression cases](../../tests/rsmali/test_phase12.py)

## Reading a projected Kotlin method

```kotlin
static final fn modelLambda1_0(content: ContentBuilder) -> Unit {  // projected · unique strings only
    requireNotNull(content, "$this$content")
    content.addText("Hello")
    return Unit
}
```

This example uses a synthetic string. Kotlin receiver metadata supplies the parameter name. The lambda alias preserves the numeric suffixes. Type names shorten in signatures when their short forms are distinct. Long argument lists split across rows. A visible null check retains the diagnostic operand. A string assignment can merge with a single argument call when the register is immediately overwritten or execution ends in return-void. Exception handlers prevent that fold. The display hides nop instructions and combines a Unit load with its return. The original method identity and byte offsets remain in the map. The browser source pane shows both instructions for folded calls.

The block renderer can fold up to eight levels of single-entry regions. Shared targets, unknown edges, exception handlers and data payloads can still leave explicit jumps. This is a constrained editable projection. Aliases do not restore original source names. Recovering natural loops and expressions in arbitrary methods remains open.

## Separate development observations

Seven private app classes were selected for the screenshot follow-up. The regenerated views removed 529 visible nop rows and reduced explicit jump occurrences from 1,191 to 953. All seven unchanged exports matched the original Smali. One prompt edit changed exactly its string operand in memory. No APK or device claim follows from these seven classes. Counts describe presentation, not human comprehension.

A separate hosted run on the small owned Field Trip fixture processed two classes and eight methods. Unchanged export, signature, payload and strict comparison passed. Total client time was 70.34 seconds. Worker installation took 41.47 seconds, initial disassembly 0.53 seconds, RSmali generation 0.028 seconds, assembly 0.91 seconds and signing with signature verification 2.53 seconds. The subsequent changes to nested blocks and long headers were checked locally. No runtime observation was made. The fixture does not establish a bottleneck for large apps.

## Next measurement

Collect timings for a fresh large input and a separately identified single-edit run. Compare generation, compilation, export verification, Android tools and transfers. Record the input hash, host, compiler revision, class count and run type. Keep the full logs private. Confirm equal untouched bytes, intended edits, and rebuild checks before attributing a performance improvement.

## Second pass · Expression recovery

The expression pass combines a field read, a zero-argument call, a cast and a return when each step consumes the preceding result. It also recognizes simple synthetic read accessors, adjacent register redefinitions and terminal Kotlin blank checks. A separate recognizer covers a nullable factory with one protected arm, a blank-string guard, a Kotlin constructor with a single default mask and a shared exception exit. The recognizer checks the labels, register relationships, mask, placeholder values and exception handling. Other shapes fall back to projected instructions. This is a narrow Kotlin pattern, not general exception reconstruction.

The display form `default × 5` means five consecutive parameters use Kotlin defaults. The actual values come from the callee. The source retains all arguments and the original mask. The visible names are aliases. Only existing mapped fields are editable. The renderer checks that folds preserve the exact list of editable fields in source order.

### Private development comparison

Seven selected classes exported unchanged byte for byte. The assistant view went from 149 to 105 lines. Lines containing numbered local names fell from 80 to 36, and explicit jumps from four to zero. The getter and factory are easier to follow on inspection. The constructor and coroutine code still expose register assignments. These counts describe one example and do not measure comprehension.

A separate Colab check regenerated all 65 classes in the assistant DEX partition of the original 14-partition APK. One arm exported unchanged views. The other inserted a short test prefix into one assistant prompt. Each arm reassembled its partition, rebuilt and freshly signed the APK, verified the signature and payload, and compared the entire re-disassembled partition against its own exported Smali. Both comparisons had zero differing files. The other 13 DEX files matched the input bytes. The regenerated DEX bytes differed from the input even in the unchanged arm. This comparison covers one partition and does not replace the earlier full-app result. Neither APK was run on a device.
