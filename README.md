# ReDexter

**[River Ferry benchmark](benchmarks/RESULTS.md)** — The frozen compiler preserved all nine methods on no-op export. One method was readable. The ticket edit passed two taps and a restart. A 64-bit fee edit was blocked. The deliberately wrong price launched and failed the behavior check as expected. See the [benchmark guide](benchmarks/README.md) for reproduction and DEX comparison limits.

ReDexter is an Android research project for understanding and editing applications you own or have permission to analyze.

**Current implementation** — A Python pipeline reconstructs Java projects from Android packages using JADX, Apktool, compiler feedback and optional model assistance. It records build evidence and includes a separate emulator comparison tool.

**[Field Trip · Android walkthrough](docs/rsmali/field-trip.html)** — Download and open the self-contained HTML to compare original Smali, readable RSmali, rebuilt Smali and actual emulator screenshots. [Results and limitations](docs/rsmali/FIELD_TRIP.md).

**RSmali prototype** — Edit selected strings and integer expressions in individual files or partitioned directories. Inspect references, calls and switches. Export only the changed tokens and audit the results. [Morning report](docs/rsmali/MORNING.md) · [Compiler guide](docs/rsmali/README.md) · [Next task](TASKS.md)

Try the offline demo from the repository root with Python 3.10 or later.

```sh
python3 -m redexter.rsmali demo
python3 -m redexter.rsmali experiment fixtures/rsmali --plan examples/rsmali/counter.json --out runs/paired-example
python3 -m redexter.rsmali observe-counter runs/paired-example
python3 -m redexter.rsmali editor runs/paired-example/project --out runs/example-editor.html
```

**[Start here — project goals, RSmali design, development phases and agent handoff](PROJECT.md)**

## Where to start

- [Existing Java pipeline and setup](docs/legacy/README.md)
- [Experiments and limitations](docs/research/RESEARCH_NOTES.md)
- [Calculator demo](examples/eval/README.md)
- [Background in Roman Urdu](docs/ReDexter-Roman-Urdu.md)

The Java pipeline produced nine clean builds on 25 development apps. Device behavior was unmeasured for those nine. A separate six-app pilot without model calls produced zero builds. These results do not measure RSmali.

## Lightweight development

Use Python 3.10 or later. From the repository root on Linux or macOS, run the following in a virtual environment.

```sh
python3 -m pip install -e '.[dev]'
python3 -m pytest -q tests/test_transfer.py tests/test_iteration3.py tests/test_iteration4.py
```

Keep Android builds, real APK experiments and device testing on isolated, authorized infrastructure. Input APKs, run archives, private credentials and local SDK receipts are excluded from the repository. The archived Colab instructions require separate local inputs.

[MIT license](LICENSE)
