# Phase 11 · Structured views and integer operands

[Phase 10 baseline](../phase10/RESULTS.md) · [Example source](Counter.smali) · [CLI](../../docs/rsmali/APK.md)

## Read a loop and change its step

The projected body of the example contains these lines.

```text
    local0 = 0
    while (local0 < limit) {
        local0 = local0 + 1
    }
    local0 = 42  // argument 1 of next call
    demo.Counter.show(local0)
    return
```

The compiler recognizes a conditional exit, a straight body and a single back edge. It reverses the exit condition for the displayed loop. Similar branches can form an if or an if/else. Shared targets, unknown edges, exception ranges and payloads keep explicit control flow. Names come from parameter metadata or a distinct object type when the slot stays unchanged. They are display hints.

Changing the step to 2 and the argument to 43 changed only two original tokens. On a private Colab CPU worker, Smali assembled this fixture and baksmali recovered both edited operands using API 28. No Android behavior was measured for this fixture.

The integer fields cover add, multiply and bitwise AND, OR and XOR in signed lit8 and lit16 forms. A const/4, const/16 or const may supply a signed integer to a final non-range static, virtual or interface call immediately followed by return-void. The register must appear once in the call, at a parameter declared I. Names, call targets, argument order and reconstructed blocks remain fixed. Each export reparses the requested view. The program can still behave differently after a legal change.

## F-Droid follow-up

The input matched public release 2000053 by SHA-256. The existing unedited rebuild passed package signature and payload checks. A separate disassembly of its three DEX files compared all 15 previously reported paths to the exported Smali. The only differences in those files were 29 omitted field initializers, comprising 16 false, 12 null and one 0x0. The strict result remains failed. The CLI now reports these counts separately from other lines and missing or added files. No defaults were silently restored.

The new MainActivity view has 247 lines, eight structured conditions, three else branches and seven explicit jumps. Its unchanged export reproduced the original Smali bytes. Each of two integer mask edits changed one operand independently in memory. This is a single-class development check. The full 24,530-class text comparison belongs to Phase 10.

## Android follow-up

The [manual workflow](../../.github/workflows/phase11.yml) fetches the pinned public APK, checks its hash, assembles a separate copy with a temporary key and requires all three DEX hashes to match the prior rebuild. On an isolated Android 11 emulator it checks foreground focus six seconds after launch and again after force-stop and restart for each variant. The launch check covers neither full behavior nor the two example integer changes. The private Colab worker lacked KVM. No Android observation has been recorded for this comparison.
