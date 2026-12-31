# ReDexter

**Phases 6 and 7** — [Android results](benchmarks/phase6/RESULTS.md) · [Evidence checker](benchmarks/phase7/README.md). All six selected edits passed their Android 11 UI scenarios using fresh signatures and matching DEX and resource contents. Five also passed strict re-disassembly. These apps were used during development.

ReDexter lets you read and edit selected Android instructions in applications you own or have permission to study. Its **RSmali** editor maps readable statements back to the original Smali bytes. Some otherwise unsupported methods now expose individual [unique string operands](benchmarks/phase3/README.md). Their other instructions stay read-only. No model is required for this workflow.

[Visual walkthrough](docs/rsmali/field-trip.html) · [Benchmark results](benchmarks/RESULTS.md) · [Compiler guide](docs/rsmali/README.md) · [Roman Urdu](docs/ReDexter-Roman-Urdu.md) · [Next tasks](TASKS.md)

## What works today

The offline CLI accepts a Smali file or directory. It supports 63 instruction forms, selected integer and string edits, a browser editor, diffs, undo, directory export, ZIP transport and evidence checks. Android packaging and emulator tests use dedicated hosted workflows for two owned fixtures. The CLI does not yet accept arbitrary APKs for a complete rebuild.

| Evidence | Observed result |
|---|---|
| [Field Trip](docs/rsmali/FIELD_TRIP.md) | Original and no-edit rebuild displayed 7. Three edits changed the result to 15. |
| [River Ferry](benchmarks/RESULTS.md) | All nine methods survived the no-op. One had a readable view. The ticket edit passed two taps and restart. The 64-bit fee edit was blocked. |
| [Assembly replay](benchmarks/RESULTS.md#what-the-dex-mismatch-means) | Twelve assemblies of identical source produced two DEX hashes and identical disassemblies. |

The table covers two owned examples. The external pilot is reported separately above. They do not establish a real-world success rate. The [next evaluation plan](benchmarks/NEXT.md) separates preservation, readability, edit success and behavior.

## Try it offline

Use Python 3.10 or later from the repository root. The first command writes nothing. Use fresh output paths for the others.

```sh
python3 -m redexter.rsmali demo
python3 -m redexter.rsmali experiment fixtures/rsmali --plan examples/rsmali/counter.json --out runs/paired-example
python3 -m redexter.rsmali audit runs/paired-example --source fixtures/rsmali --plan examples/rsmali/counter.json
python3 -m redexter.rsmali observe-counter runs/paired-example
python3 -m redexter.rsmali editor runs/paired-example/project --out runs/example-editor.html
```

Open the generated HTML locally to inspect or change the planned edits. The [editor guide](docs/rsmali/README.md#offline-browser-editor) explains how to apply a downloaded plan. The Python observations cover the Counter and Score fixtures only. For actual Android screenshots, download the visual walkthrough above and open it locally.

## Development and research

- [Project guide](PROJECT.md) explains the architecture, scope and roadmap. [Progress](PROGRESS.md) records tested revisions and limitations.
- [Contributor guide](AGENTS.md) lists the lightweight tests. In a virtual environment, install development dependencies with `python3 -m pip install -e '.[dev]'`. Keep Android builds and device runs on authorized isolated workers.
- [Benchmark guide](benchmarks/README.md) explains the controls and evidence checks. [Research notes](docs/research/RESEARCH_NOTES.md) distinguish current measurements from the earlier study.
- The separate [Java reconstruction pipeline](docs/legacy/README.md) produced 9 clean builds on 25 development apps. Its [calculator example](examples/eval/README.md) used assisted repairs. Neither measures RSmali.

Keep APKs, private inputs, credentials, signing material and generated workspaces out of Git. [MIT license](LICENSE)
