# RSmali 1 · Offline compiler guide

[Phases 14 and 15](../../benchmarks/phase13_3/README.md#reading-and-editing) recover selected terminal expressions, conditional returns and do-while loops. Unique string literals in supported instance constructors are editable. Mapped projected integer operations allow switching among `+`, `*`, `&`, `|` and `^` within the original lit8 or lit16 encoding. Registers, branch targets and reconstructed control flow stay fixed. Regenerate older views before editing.

The [expression pass](../../benchmarks/phase12/README.md#second-pass--expression-recovery) shortens selected getters, register chains and Kotlin factories. A display such as `default × 5` represents five consecutive Kotlin default arguments. Generated aliases and control flow stay read-only. Use mapped fields for projected methods.

Run from the repository root with Python 3.10 or later. No Android SDK, model, network or installation is needed for the standalone command.

```sh
python3 -m redexter.rsmali demo
```

[Expected terminal output](demo.txt) · [Smali input](../../fixtures/rsmali/Counter.smali) · [Readable view](../../fixtures/rsmali/Counter.rsm)

## Read RSmali in VS Code

The [Phase 12 guide](../../benchmarks/phase12/README.md) shows how Kotlin receivers, string calls, synthetic names, nested blocks and Unit returns are displayed. Create a fresh project to regenerate old views. Plans depend on the exact compiler output and line numbers.

Build and install the local grammar with these commands from the repository root.

```sh
python3 editors/vscode/package.py
code --install-extension editors/vscode/rsmali.vsix
```

Reopen a .rsm file or select RSmali from the language picker. Soft wrapping keeps long strings on one physical line. The grammar has no executable extension code.

## Reading projected methods

When strict translation stops, ReDexter can still display the method as a projection. A header marked `projected · read-only` or `projected · unique strings only` distinguishes it from a verified method. Kotlin and Java bytecode share this display. Compiled names, including synthetic lambdas, may remain visible. The renderer cannot recover the original Kotlin source.

A projected call can look like `result = logger.lookup(arg1)`. Simple casts display as `arg1 = arg1 as java.lang.String`. Local and argument names represent reusable register slots, and `receiver` is a mutable copy of the incoming instance when its slot is reused. A test against `zeroOrNull` means the bytecode tests zero bits and the display cannot determine whether they represent a number, false or a null reference. Catch ranges and jump labels preserve control flow. Unknown instructions are marked `smali |`. Annotation details, comments and debugging directives remain available in the original Smali.

The [Phase 11 renderer](../../benchmarks/phase11/README.md) displays simple branches and loops as blocks. Projected methods can expose highlighted strings, integer expression operands and integer constants passed to a final call. The header identifies the available edit types. Use the offline editor to see them. Old views and plans may no longer line up with the new display. Keep a backup before creating a fresh project from the original Smali. See the [comparison guide](../../benchmarks/phase10/README.md) for how coverage is measured.

## Phase 16 · Editing arithmetic in a verified method

Edit the generated `.rsm` file directly. In a verified static method with only integer arguments, straight-line integer assignments and an integer return, you can replace a register expression with a literal expression or the reverse. You can also add up to eight assignments to the returned local immediately before its original return. Each inserted line must use four spaces of indentation. Keep all original assignments and the return.

For example, the owned [Counter fixture](../../fixtures/rsmali/Counter.rsm) starts with this method.

```text
public static fn calculate(a: i32, b: i32) -> i32 {
    result = a + b
    return result
}
```

Change it to compute three times the second argument plus the first.

```text
public static fn calculate(a: i32, b: i32) -> i32 {
    result = b * 3
    result = result + a
    return result
}
```

The compiler reuses the original register frame. It emitted these instructions in the private Colab DEX check.

```smali
mul-int/lit8 v0, p1, 0x3
add-int v0, v0, p0
return v0
```

Use existing initialized aliases, one operator per line, and canonical decimal integers. Register pairs support `+`, `-`, `*`, `&`, `|` and `^`. Literal expressions omit subtraction and use signed 8-bit or 16-bit operands. The larger form requires both registers to fit four bits. Existing literal-only edits keep the original width. Register-only substitutions within an existing expression remain restricted. Object methods, branches, loops, raw instructions and projected methods are outside this extension.

RSmali reparses the emitted method and checks that rendering it reproduces the edited statements. It preserves surrounding comments and original line endings. The map describes the original file. An inserted group is counted as one patch at the return, regardless of the number of instructions. The offline field editor still handles individual mapped fields.

## Choose a workflow

| Input or goal | Command or guide |
|---|---|
| One Smali file or a directory | `open` followed by `check`, `diff`, `export` and `verify` |
| A checked set of edits on a directory | [experiment](#one-command-experiment) and [audit](#independent-evidence-check) |
| Browse without a server | [editor](#offline-browser-editor) exports plans. `preview` shows a read-only snapshot. |
| Standalone APK | [Import and rebuild with the Colab-backed CLI](APK.md) |
| Owned APK experiment | [Field Trip](FIELD_TRIP.md) and [River Ferry](../../benchmarks/README.md) use dedicated hosted jobs. |

A method can be fully readable, partially editable or read-only. Unclear boundaries can block file import. Check `coverage` on a source file or `report` on a project before assuming a particular target can be changed. The standalone CLI operates on Smali. It does not decode arbitrary APKs.

## Edit a repeated string by its call site

[Example and commands](../../benchmarks/phase5/README.md#owned-example) · [Measured results](../../benchmarks/phase5/RESULTS.md)

Use `discover` on the original directory. A duplicate stays blocked for ordinary value selection. After reviewing the context, `plan-context` can bind the candidate ID to a unique immediate invocation and zero-based argument. `apply-context` rechecks the plan and exports a separate tree. It accepts no inferred method or fallback match. If two copies feed the same call argument, both remain blocked. This opt-in workflow leaves ordinary editor maps and coverage unchanged.

## Find a string when a method name has changed

Use the original disassembled source directory. The [Phase 4 trial](../../benchmarks/phase4/README.md) covers renamed and moved targets. The following example searches an owned fixture with an intentionally outdated name.

```sh
mkdir -p runs/label-search/smali
cp benchmarks/phase3/Label.smali runs/label-search/smali/Label.smali
python3 -m redexter.rsmali discover runs/label-search --literal Ready --method 'Lsample/Label;->old(Ljava/lang/Object;)Z' --partition smali
```

**Review the context.** Matches use exact decoded text in supported const-string and jumbo syntax, including empty strings. The scanner skips resource strings, dynamically constructed text and unsupported escape forms. It ranks the original method before other methods of the same class, then other classes. The optional partition breaks ties. No hint restricts the scan. Output includes the file, partition, method, original line, view line, nearby instructions, number of matches within that method, and any blocking reason. A null blocking reason means the field is eligible for a plan. It does not certify what the field does.

The default output lists up to 50 locations. Use `--limit` from 1 to 1000. The total and duplicate checks always cover the full scan. A truncated report omits some locations. Keep these reports private.

**Prepare a separate plan.** Only after reviewing the context, set SITE to the full candidate ID you chose. The next command rescans the source and prints a plan. It never chooses the first candidate. A different snapshot or an ambiguous operand blocks planning. The ID identifies a site and is not a signature or a record of human consent. Use fresh output paths outside the input tree.

```sh
python3 -m redexter.rsmali plan-string runs/label-search --literal Ready --reviewed "$SITE" --to Go > runs/label-plan.json
python3 -m redexter.rsmali experiment runs/label-search --plan runs/label-plan.json --out runs/label-evidence
python3 -m redexter.rsmali audit runs/label-evidence --source runs/label-search --plan runs/label-plan.json
```

Only the experiment produces a separate edited tree. The plan binds the chosen file hash, method and line. Discovery never rewrites the original request, an existing plan or the source.

## Try the saved-project workflow

The commands below create new paths. Choose a different output directory on subsequent runs. The installed `redexter rsmali` command accepts the same arguments.

```sh
python3 -m redexter.rsmali open fixtures/rsmali/Counter.smali --out runs/example
python3 -m redexter.rsmali export runs/example --out runs/control
cmp fixtures/rsmali/Counter.smali runs/control/Counter.smali
python3 -m redexter.rsmali verify runs/example runs/control
```

In `runs/example/view/Counter.rsm`, change `result = count + 1` to `result = count + 2` and `result = a + b` to `result = a - b`. The one-command demo makes those changes in memory. The commands below read the saved view.

```sh
python3 -m redexter.rsmali check runs/example
python3 -m redexter.rsmali diff runs/example
python3 -m redexter.rsmali preview runs/example --out runs/comparison.html
python3 -m redexter.rsmali export runs/example --out runs/changed
python3 -m redexter.rsmali undo runs/example
python3 -m redexter.rsmali coverage fixtures/rsmali/Counter.smali
```

The HTML page is a static snapshot with linked line numbers and highlighted editable tokens. Open it locally. Regenerate after changes. Undo restores the entire baseline view and keeps a sibling backup, including invalid edits. The original input and previous exports remain untouched. Errors return exit code 2. A successful check means the view is consistent with the stored source. A completely opaque file can still pass with zero readable methods.

## Partial string edits

[Worked example and preview](../../benchmarks/phase3/README.md) · [Source mapping](../../redexter/rsmali/partial.py)

In a raw block marked `unique strings only`, edit only highlighted double-quoted string operands. Keep the raw prefix, spacing, suffix and comments identical. The editor and CLI use the same byte spans. The `partial_strings` object in coverage reports counts eligible sites by full method identity. The same identity remains in `blocked` with its reason for failing full translation. Partial methods never raise the readable count.

A string must be unique by decoded value among constant strings in that method. An invalid register, unclear frame, invalid escape or uncertain directive can leave the entire block read-only. A replacement that would collide with another value is rejected. If an old source map fails validation, reimport the original into a new workspace and review edits separately.

## Language

The following describes generated method syntax. Each statement occupies one line. Preserve line order, indentation, spaces, names and labels. A single trailing semicolon is optional on instructions. The syntax represents the original instruction sequence. It cannot express arbitrary new methods.

```text
method      = modifiers "fn" name "(" parameters? ")" "->" "i32" "{" body "}"
parameters  = name ":" "i32" ("," name ":" "i32")*
body        = (label ":" | instruction ";"?)*
instruction = name "=" (integer | name | unary name | name binary (name | integer))
            | "if" name comparison (name | "0") "goto" label
            | "goto" label | "return" name
unary       = "-" | "~"
binary      = "+" | "-" | "*" | "&" | "|" | "^"
comparison  = "==" | "!=" | "<" | "<=" | ">" | ">="
integer     = "0" | "-"? nonzero_digit digit*
```

In the integer subset, only supported literals and operators can change. The available operators depend on the original encoding. Changing behavior, including loop termination, is possible. Check behavior separately before relying on an edit.

| Forms | Count | Writable tokens |
|---|---:|---|
| const/4, const/16, const | 3 | Signed 4, 16 or 32-bit decimal literal |
| add, sub, mul, and, or, xor with -int | 6 | Binary operator within this group |
| add, mul, and, or, xor with -int/lit8 | 5 | Operator within this group and literal from −128 through 127 |
| if-eq, ne, lt, le, gt, ge and corresponding zero comparisons | 12 | Comparison within the same operand shape |
| /2addr variants of the six binary operations | 6 | Operator only. The destination must already hold an integer |
| add, mul, and, or, xor with -int/lit16 | 5 | Operator and signed 16-bit literal |
| neg-int and not-int | 2 | Unary minus or bitwise complement |
| move, move/from16, move/16, goto, goto/16, goto/32, return | 7 | None |

For example, `a + b` can become `a - b`. The literal form `count + 1` can become `count + -1`. Changing its plus sign to minus is rejected because that encoding has no matching subtraction in this group. Hex input is displayed as decimal. Changed hex values use lowercase hexadecimal. Unchanged tokens retain their original spelling.

## How it works

1. `parser.py` reads UTF-8 LF or CRLF bytes. The owner and full descriptor identify each method within a single file. Broken boundaries or duplicate identities stop import. Unknown signatures, directives and instructions prevent full translation. Class-level material stays in the source copy.
2. `model.py` stores immutable source spans with one-based line numbers and zero-based half-open byte offsets. The parser checks narrow integer signatures, frame limits, register encodings, branch offsets, labels, reachability and register definitions at joins. It accepts .locals or .registers, named p parameters and v locals. Instance p0 is reserved. A single integer argument is called count even when its meaning is unknown. Object parameters use positional names. Aliases are mechanical.
3. `view.py` renders display rows and maps each editable field to an opcode or literal span. Opaque methods appear in raw blocks with either zero fields or individual verified string operands. The source copy retains exact bytes. The view adds prefixes and normalizes line endings.
4. `edits.py` matches each line against the original template, checks ranges and operator choices, splices disjoint byte ranges and reparses the output. The rendered result must match the requested normalized view.
5. `project.py` saves project.json, original/, view/ and maps/source.json. DEX identity is null for standalone files. Each reopen reconstructs the manifest and map and checks exact stored bytes. Hashes detect accidental drift. They cannot authenticate a workspace rewritten by another party. Keep workspaces private. Export verifies a temporary tree before renaming it to a fresh path.

This is a constrained editor for well-formed inputs. It does not implement the full Smali grammar, Android verification, DEX assembly, arbitrary register allocation, type inference or execution. A successful parse cannot establish that an app will run.

## Directory projects · schema 2

Point open at an owned fixture directory. Use a separate destination outside the input. Projects preserve every regular file and empty folder, including binary resources. Do not include private data. Avoid simultaneous edits during export. Links, special files and Git metadata are rejected. Permissions, timestamps and other filesystem metadata are outside the byte comparison.

```sh
python3 -m redexter.rsmali open fixtures/rsmali --out runs/tree
python3 -m redexter.rsmali check runs/tree
python3 -m redexter.rsmali preview runs/tree --file Score.smali --out runs/score.html
python3 -m redexter.rsmali report runs/tree
python3 -m redexter.rsmali export runs/tree --out runs/tree-out
python3 -m redexter.rsmali verify runs/tree runs/tree-out
python3 -m redexter.rsmali undo runs/tree --file Score.smali
```

With top-level smali/ or smali_classesN/ directories (N ≥ 2), only those directories supply classes. Files elsewhere are preserved as resources. Otherwise the whole tree is a single partition. An owner may recur across partitions. Two copies within one partition stop import. This preserves input identities without claiming Android would load duplicate classes.

The project records file hashes, owners and partition-relative identities. Edit view/ files using the original paths with .rsm extensions. For preview and undo, --file takes the original relative .smali path. Undo backs up the selected view at the project root. A missing or additional view blocks validation. Export stages files before publishing the complete tree. Verification compares every path, empty directory and output byte against the current project, including unchanged resources. Report emits JSON per class with hashes, coverage and token spans. These text commands leave assembly and device stages as not_run. The independent [Android results](../../benchmarks/RESULTS.md) report them separately.

## One-command experiment

```sh
python3 -m redexter.rsmali experiment fixtures/rsmali --plan examples/rsmali/counter.json --out runs/paired-example
```

Run from the repository root with a new destination. The [checked plan](../../examples/rsmali/counter.json) identifies each file, original file SHA-256, full method descriptor, one-based view line, exact prior text and replacement text. Each line can appear once. The compiler validates every proposed change. An invalid request fails without publishing the experiment directory.

The result includes a reusable project/, byte-identical control/, intentional edited/, comparison pages under preview/, canonical plan.json, changes.diff and evidence.json. Each run checks all original paths and bytes and the exact set of changed files. Hashes in evidence.json refer to the original input and edited export. The control and edited output contain copies of all source resources, so keep results private. No APK tools run.

## Offline browser editor

Generate a standalone HTML file from a validated project. The page contains a copy of mapped source lines. Keep it private. No server, connection, browser extension or model is required.

```sh
python3 -m redexter.rsmali editor runs/paired-example/project --out runs/editor.html
```

Open runs/editor.html locally in a JavaScript-enabled browser. Select a file, filter methods and edit green fields. Existing edits in the project appear immediately. Restore original file clears every edit in that file, including hidden rows. Undo reverses the latest action across all files. Closing or reloading loses unsaved changes.

Download edit plan creates redexter-plan.json. This file contains all changes against the original, including any already present when the page was generated. Run the compiler against the original source directory. For example, on Linux with the default downloads directory, use the following command.

```sh
python3 -m redexter.rsmali experiment runs/paired-example/project/original --plan "$HOME/Downloads/redexter-plan.json" --out runs/browser-result
```

The browser never writes directly to a project. The Python compiler checks the plan and produces a separate project and exports. Use a new output directory and the actual downloaded filename for subsequent experiments. The page embeds all classes in memory, so start with small fixtures.

## Counter behavior checks in Python

```sh
python3 -m redexter.rsmali observe-counter runs/paired-example
```

This command expects the paired Counter and Score example with the exact intended behavior of examples/rsmali/counter.json. It reads the two exported Smali trees independently of the compiler parser and evaluates only the small set of operations used in these fixtures. It checks two sequential taps per version, signed comparisons, integer wraparound, a loop, a reset and arithmetic. Each evaluation has a 2,048-step limit.

Exit 0 means the observations matched. Exit 1 means at least one expectation failed. Exit 2 indicates input or evaluation errors. The output is JSON. This is a limited Python model, so keep the separate export verification, assembly and Android behavior checks.

## Extended language and file support

The current table has 64 recognized instruction forms. The integer grammar above covers 46. The remaining 18 are listed below. A recognized instruction can appear in a read-only method if its surrounding code is unsupported.

| Family | Forms | Editable surface |
|---|---|---|
| Text | const-string | Quoted literal only |
| References and results | new-instance, move-object, move-result, move-result-object, return-object, return-void | Fixed destinations, receivers and types |
| Fields | iget, iput, iget-object, iput-object | Fixed member identity and field type |
| Calls | invoke-static, invoke-virtual, invoke-interface, invoke-direct, invoke-super | Fixed targets, register lists and result sequences |
| Dispatch | packed-switch, sparse-switch | Fixed table, keys and targets. Supported constants and operators inside branches can change |

**Strings.** Hash characters inside quotes are preserved. Write quoted UTF-8 text using double quotes, escaped backslash or quote, common JSON control escapes or four-digit Unicode escapes. Raw control characters, NUL, unpaired surrogates and unsupported escape sequences are blocked. Existing valid spelling stays byte-identical unless changed. Older Counter workspaces containing a read-only title() must be reimported into a fresh directory. Save prior edits separately first. The compiler rejects stale maps.

**Structured instance methods.** A no-argument base constructor can appear as `super()`. Selected void methods show chained receivers, calls to the declared superclass, object construction, field stores and a single final guard or if/else. A zero used as an object argument displays as `null`. Boolean arguments display as `true` or `false`. A shared literal can appear as a single binding such as `val enabled = true`. Editing that value affects every use. Mapped string, integer and boolean tokens are editable. Method names, call targets, conditions and null arguments remain fixed. This is a projection of compiled instructions and does not resolve external class hierarchies. Unrecognized flows keep the existing fallback.

If a project generated with an older renderer fails a mapping check, keep a backup and run `python3 -m redexter.rsmali open OLD/project/original --out NEW/project`. This creates fresh unedited views. Review and reapply any previous changes separately.

**Calls and objects.** Straight-line methods can have integer or exact object descriptors and return an integer, an object or void. The compiler checks register widths, exact receiver and argument types, constructor pairing, typed field access and result adjacency. The readable callResult represents the preceding invocation. New class hierarchies, assignability, range calls, wide arguments and inferred dispatch are outside this version. No target resolution across libraries or execution of calls occurs in the editor. Use the original class descriptor and member signature to disambiguate overloads.

**Flow.** Integer paths can include loops, comparisons and a single trailing packed or sparse switch payload. Every case and the default fall-through are checked for defined registers. The default keyword next means the instruction immediately after the switch. Signed switch keys must be ordered. Unknown cases, more complex mixed reference and branch flow, exception handlers and multiple tables fall back to raw Smali. The compiler keeps explicit jumps instead of inferring arbitrary source loops.

**Files.** The separate [FileLabel example](../../fixtures/FileLabel/Label.smali) demonstrates an editable string passed into a File constructor and the existing getName call. No file operations are performed by parsing it. For source transport the following commands preserve ordinary file bytes, relative paths and empty directories.

```sh
python3 -m redexter.rsmali pack fixtures/FieldTrip --out runs/trip-source.zip
python3 -m redexter.rsmali unpack runs/trip-source.zip --out runs/trip-source
```

The ZIP transport is limited to 10,000 entries and 64 MiB uncompressed. It rejects duplicate paths, traversal, links, encrypted entries and special files. Only stored and deflated entries are supported. This transports a source tree. Use the hosted Android workflow for APK packaging.

## Independent evidence check

```sh
python3 -m scripts.field_trip fixtures/FieldTrip runs/trip-example
python3 -m redexter.rsmali audit runs/trip-example --source fixtures/FieldTrip --plan runs/trip-example.json
```

Keep a trusted copy of the original tree and intended plan outside the bundle. The checker reconstructs the expected project, compares hashes, verifies change offsets and old tokens, reapplies the recorded bytes and compares the whole inventory including maps, views, preview pages, diff and report. Extra files in the bundle are rejected. Save additional results alongside it. The checker shares the compiler and rendering code. It can catch drift but cannot authenticate a replaced trusted input or independently prove compiler correctness. The hosted DEX comparison and emulator observations provide separate checks.

The [Field Trip notes](FIELD_TRIP.md) explain the Android workflow and give the actual measured results.
