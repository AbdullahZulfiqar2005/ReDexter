# ReDexter

ReDexter lets you read and edit selected Android instructions in applications you own or have permission to study. Its **RSmali** editor maps readable statements back to the original Smali bytes. Some otherwise unsupported methods now expose individual [unique string operands](benchmarks/phase3/README.md). The [Phase 11 renderer](benchmarks/phase11/README.md) also recognizes simple blocks and selected editable integer operands. No model is required for this workflow.

[Visual walkthrough](docs/rsmali/field-trip.html) · [Benchmark results](benchmarks/RESULTS.md) · [Compiler guide](docs/rsmali/README.md) · [Roman Urdu](docs/ReDexter-Roman-Urdu.md) · [Next tasks](TASKS.md)

## Research and current results

**[Phase 18 briefing](docs/research/README.md)** · [Two-page proposal](docs/research/PROPOSAL.pdf) · [Prior work](docs/research/LITERATURE_REVIEW.md) · [Study design](docs/research/STUDY_DESIGN.md)

[Phase 17](benchmarks/phase17/README.md) rebuilt all five untouched APKs with strict comparison. One app met the string-selection rule and its requested edit passed. The other four had no qualifying target. These apps were never launched. [Six earlier Android scenarios](benchmarks/phase6/RESULTS.md) passed on selected development examples.

[Edit integer expressions](docs/rsmali/README.md#phase-16--editing-arithmetic-in-a-verified-method) · [Reuse a private Colab session](docs/rsmali/APK.md#reuse-a-private-session) · [Timing evidence](benchmarks/phase13_3/README.md)

## Start with a standalone APK

From an activated ReDexter environment with an authenticated Colab CLI, run the following command on an APK you are allowed to upload and edit.

```sh
redexter path/to/app.apk --colab --out runs/my-app
# Inspect only, then edit a supported operand in runs/inspect/project/view
redexter path/to/app.apk --colab --decompile --out runs/inspect
redexter path/to/app.apk --colab --incremental --project runs/inspect/project --out runs/edited
```

[APK workflow](docs/rsmali/APK.md) · Download a project, edit its RSmali files and rebuild from the same terminal. The private CPU worker handles Android tools and signs each copy with a disposable key.

## What works today

The offline CLI accepts a Smali file or directory. It supports 64 instruction forms, selected integer, boolean and string edits, a browser editor, diffs, undo, directory export, ZIP transport and evidence checks. Android packaging and emulator tests use dedicated hosted workflows for two owned fixtures. The APK command does not run the app on a device.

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
