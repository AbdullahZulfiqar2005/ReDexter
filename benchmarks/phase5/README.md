# Phase 5 · Reviewed string edits

[Measured results](RESULTS.md) · [Machine-readable evidence](results.json)

## Registered follow-up

Use the three pinned original APKs and the [reviewed locations](protocol.json) from [Phase 4](../phase4/README.md). Keep the old method names in the protocol. Preserve all previous results. This is a developer-reviewed retry on known failures. The review was performed by Codex using the saved disassembly and the previously defined tasks.

| App | Reviewed consumer and zero-based argument | Expected effect |
|---|---|---|
| Heading Calculator | String.format argument 1 | 0 becomes [0]. A separate wrong control should show x0. |
| PhoneFoneFun | TextView.setText argument 0 after the goodbye action | Hang-up changes the display to Bye. Other empty strings must remain unchanged. |
| Signboard | Dialog builder setPositiveButton argument 0 | OK becomes Apply. Cancel stays unchanged. |

Require the original candidate ID, file hash, line, partition and context hash. The exact literal must feed the specified call immediately in one unambiguous location within the method. Do not search for an alternative on failure. Count all requested edits, retain the negative separately and compare the edited and direct disassemblies. Report export, assembly, signature, strict comparison and device observation independently.

## Owned example

The [input](owned/smali/Labels.smali) loads Ready twice. The first use supplies a hint. The second sets visible text. The [reviewed example](example.json) changes only the second value to Go. This was tested as a text export.

```sh
python3 -m redexter.rsmali discover benchmarks/phase5/owned --literal Ready
python3 -m redexter.rsmali apply-context benchmarks/phase5/owned --plan benchmarks/phase5/example.json --out runs/labels-changed
```

To create a different plan, review the candidate context first. Set SITE to the selected full ID and write the plan outside the source directory.

```sh
python3 -m redexter.rsmali plan-context benchmarks/phase5/owned --literal Ready --reviewed "$SITE" --to Start > runs/labels-plan.json
python3 -m redexter.rsmali apply-context benchmarks/phase5/owned --plan runs/labels-plan.json --out runs/labels-start
```

The ordinary editor and plan-string still reject duplicate selection by value. The separate context workflow rechecks the candidate, complete source snapshot, method, register and call site. It accepts an immediate non-range invocation where the loaded register appears once as a String or CharSequence argument. It skips blank lines, comments and numeric .line directives. Labels, intervening instructions, repeated occurrences of the same literal feeding the same call argument, and replacements already present in the method are rejected. No control-flow or type inference across instructions is attempted. A call site alone cannot establish the intended UI behavior. Keep reviewed plans private and trusted. Hashes detect changes to source and context but do not authenticate whoever supplies a plan.

## Reproduce on private Colab

Use a full checkout, fresh paths and a CPU session with no Drive mount. Protocol revision 7321537 precedes compiler revision 0110369. Set PILOT to the private remote directory printed by the job.

```sh
python3 -m scripts.phase5
colab new -s redexter-phase5
colab exec -s redexter-phase5 -f runs/phase5/job.py --timeout 900
python3 -m scripts.phase5 --compare "$PILOT" > runs/phase5/compare.py
colab exec -s redexter-phase5 -f runs/phase5/compare.py --timeout 600
colab download -s redexter-phase5 "$PILOT/private.zip" runs/phase5/private.zip
colab download -s redexter-phase5 "$PILOT/comparison.json" runs/phase5/comparison.json
python3 -m scripts.phase5 --summary runs/phase5/private.zip runs/phase5/comparison.json
colab stop -s redexter-phase5
```

The extra comparison reads the two disassemblies of the signed direct and edited builds. It checks file inventory and requires exactly the named operand to change in the requested method at the reviewed call. It shares the underlying disassembler with the build trial. It cannot prove runtime equivalence.
