# Phase 10 · Partial method readability

[Results](RESULTS.md) · [Language guide](../../docs/rsmali/README.md) · [Text-only comparison](check.py)

## What changed

When the strict parser rejects a method, the renderer now attempts to explain instructions individually. It parses descriptors, parameter slots, wide arguments, arrays, annotations, casts, fields, exception ranges, math and calls. It pairs adjacent constructors and call results when the operands match. An unfamiliar operation stays visible with a `smali |` marker. Missing frame boundaries or an unrecognized signature can still require the old raw view. Debug lines and annotation bodies stay in the original bytes even when the projection hides them.

Strings remain writable only where the original scanner independently identifies a unique operand. Other projected statements are read-only. A selected literal still has a byte span in the original file. The compiler reparses the result and checks that the available fields remain stable.

## How to read the counts

Each method enters exactly one category. The legacy `readable_methods` field is unchanged.

| Category | Meaning |
|---|---|
| verified | The existing checked grammar recognized the method. This does not establish runtime equivalence. |
| projected | Outside the verified grammar. The display contains projected instructions and no leftover raw instruction rows. |
| mixed | Both projected instructions and raw rows appear. |
| declarations | A signature and possibly metadata, with no projected or raw instruction row. |
| raw | The method could not be projected or no instruction could be explained. |

These measure display coverage. An instruction can be displayed without type inference. A projected block can still include low-level jumps, tables, synthetic names, reused slots or bit patterns, even when no raw row appears. Count editability separately.

## Repeating the comparison

Use a fresh private CPU Colab runtime with no Drive mount. Build a private source.zip containing the unmodified project.json as baseline.json and project/original/ under source/. Verify each source hash. Keep this archive and generated views, maps and app identifiers out of Git.

Place the source ZIP at /content/source.zip and the compiler checkout in /content/phase10. From that directory run the following command.

```sh
python3 -u -m benchmarks.phase10.check
```

The worker verifies each class against its baseline hash, method count and original strict coverage. It compiles the unedited rendered text and requires the same bytes and no patches. It saves private batches of views and maps and a summary with batch digests. Verify all digests and paths before replacing any views. Preserve old projects separately, especially user edits. No APK is built, installed or executed.

The owned [Phase 10 plan](plan.json) targets the unchanged Phase 3 Label source in the new syntax. The earlier plan is retained as historical evidence. A plan whose line or original text changed must be reviewed again.
