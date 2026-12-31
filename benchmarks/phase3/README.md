# Phase 3 · Partial string editing

[Measured results](RESULTS.md) · [First pilot](../phase2/RESULTS.md)

## Registered comparison

Keep the Phase 2 compiler and results reproducible at da9c5a9. For an owned example use a boolean-return method with a cast and a single string. Require identical untouched bytes and exactly one changed literal after export. Reject changed registers, comments, boundaries, duplicate decoded values, collisions, malformed escapes and stale inputs. Do not treat partial methods as readable.

Run the same five Phase 2 requests and negative without renaming targets or changing the oracle. These are development regressions. Separately evaluate one previously unrun project, [Signboard](https://github.com/vdavid/signboard/tree/30b324c7fb4f7bc01c4e1722b1c39df8f1d435b1). Upstream source was inspected for task selection. On fresh launch long press the board. Expect OK before and Apply after, with Cancel unchanged. Enter test text and check persistence after relaunch. These actions require a separate device protocol. Retain missing identities and unsupported cases. Report exports, signed outputs, strict comparisons and UI results separately.

## How the edit works

The [owned fixture](Label.smali) includes a cast and a boolean return. Both remain opaque to the structured compiler. The [preview](preview.html) shows the only editable operand in the raw method. In this example a string comparison changes from Ready to Go. The assembler still sees the same register and opcode.

```smali
    const-string v0, "Ready" # keep
```

```smali
    const-string v0, "Go" # keep
```

The parser checks class and method boundaries. A separate scanner checks a narrow descriptor and frame grammar and identifies const-string or const-string/jumbo operands on physical lines. It compares decoded values within one method, so two spellings of the same string cannot be selected by value. The editor receives the exact byte span of each unique quoted token. It never reconstructs the rest of the instruction. The export is parsed again to ensure the requested view and editable sites remain consistent. Unknown code is preserved without claiming its type safety or meaning.

An old workspace whose generated map differs needs a fresh import from its original Smali. Keep existing edits and workspaces separately. Newly exposed strings can include internal keys as well as labels. Inspect the use before editing and test behavior independently.

## Reproduce the text example

The [checked plan](plan.json) binds the original file hash, method identity and exact before and after text. Use fresh paths.

```sh
mkdir -p runs/phase3/owned/smali
cp benchmarks/phase3/Label.smali runs/phase3/owned/smali/Label.smali
python3 -m redexter.rsmali experiment runs/phase3/owned --plan benchmarks/phase3/plan.json --out runs/phase3/proof
python3 -m redexter.rsmali audit runs/phase3/proof --source runs/phase3/owned --plan benchmarks/phase3/plan.json
```

The original control remained byte-identical. The audit checked ten files and one changed token. This example was tested at the text level only.

## Reproduce the private APK trial

Use a full checkout. The protocol and owned fixture were registered at d557cad. The launcher archives the compiler and runner at a47804c. Private inputs are fetched and checked in Colab. Do not mount Drive. Use fresh output directories and keep each attempt. An exit code of one can reflect a strict comparison failure after a complete report.

```sh
python3 -m scripts.phase3
colab new --session redexter-phase3
colab exec -s redexter-phase3 -f runs/phase3/job.py --timeout 1200
```

Set PILOT to the remote directory printed by the job. Keep the runtime until the private receipt and comparisons have been copied.

```sh
colab download -s redexter-phase3 "$PILOT/private.zip" runs/phase3/private.zip
python3 -m scripts.phase3 runs/phase3/private.zip
python3 -m scripts.phase3 --compare "$PILOT" > runs/phase3/compare.py
colab exec -s redexter-phase3 -f runs/phase3/compare.py --timeout 600
colab download -s redexter-phase3 "$PILOT/comparison.json" runs/phase3/comparison.json
colab stop -s redexter-phase3
```

The extra comparison reuses the disassembler and checks the direct and edited APKs without consulting editor mappings. It covers the pinned single-DEX string tasks. It cannot detect shared disassembler defects or substitute for an Android observation.

Generate the public summary only after checking that errors are suitable for publication.

```sh
python3 -m scripts.phase3 --summary runs/phase3/private.zip runs/phase3/comparison.json
```
