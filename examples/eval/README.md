# Expression Evaluator reconstruction demo

> **Historical Java workflow.** These instructions apply to the earlier reconstruction pipeline. For current RSmali work use the [compiler guide](../../docs/rsmali/README.md), [benchmark results](../../benchmarks/RESULTS.md) and [task queue](../../TASKS.md).

This example rebuilds the F-Droid release of Expression Evaluator 1.2 (dudeofx.eval, version 102). It uses the APK and local model weights. It does not use the upstream Java source. The generated project compiles recovered Java and resources with Gradle.

This is an assisted example for one pinned APK. The script rejects other APKs. The two reviewed rules restore the identifier start index and floating-point division using evidence from Smali. For a separate broken loop, Qwen generates one statement from a hand-selected Java gap and the aligned Smali tail. The retry prompt narrows the choice to two keywords. This is a development demo, not a blind evaluation of general repair ability.

## Rebuild from this workspace

Run from the repository root. Pick a new output directory for each run. Outputs include the project, compiler logs, alignment report, model prompts and responses, tests and a source diff.

```sh
.venv/bin/python examples/eval/rebuild.py --out runs/eval-next
```

The debug APK is under `runs/eval-next/project/app/build/outputs/apk/debug/app-debug.apk`. It uses a different signing key from the original. Keep test installations on an isolated emulator.

## Setup on a new machine

Install the repository in editable mode and use JDK 21, SDK platform 36, Android Build Tools 34/35, JADX 1.5.7 and Apktool 3.0.3. The first Gradle run needs its wrapper and dependencies available. These Linux commands install the additional inference environment and download the inputs. The rebuild script checks both file hashes.

```sh
mkdir -p inputs tools/local-ai
curl -fLSs https://f-droid.org/repo/dudeofx.eval_102.apk -o inputs/eval.apk
uv venv --python 3.11 tools/local-ai/venv
uv pip install --python tools/local-ai/venv/bin/python --only-binary :all: --extra-index-url https://abetlen.github.io/llama-cpp-python/whl/cpu llama-cpp-python==0.3.38
curl -fLSs https://huggingface.co/Qwen/Qwen2.5-Coder-1.5B-Instruct-GGUF/resolve/f86cb2c1fa58255f8052cc32aeede1b7482d4361/qwen2.5-coder-1.5b-instruct-q4_k_m.gguf -o tools/local-ai/qwen.gguf
```

For other small Java questions the local CPU model also accepts a prompt on standard input. The response includes timing and token usage. Generation is limited to 96 tokens and a 4096-token context.

```sh
echo 'Write a Java method that sums two integers.' | tools/local-ai/venv/bin/python examples/eval/local_model.py tools/local-ai/qwen.gguf
```

## Compare Android behavior

The UI test removes existing copies of dudeofx.eval and its data on the dedicated emulator. It checks the AVD name and screen size before running. Use only a disposable Android 28 x86_64 AVD named redexter28 on emulator-5580 with a 540x960 screen, 240 dpi, and the stock English keyboard. The Done key must be at (500, 910).

This workspace already has that image and AVD under tools/test-sdk. Start it in another terminal from the repository root.

```sh
export ANDROID_HOME="$PWD/tools/test-sdk" ANDROID_SDK_ROOT="$PWD/tools/test-sdk" ANDROID_AVD_HOME="$PWD/tools/test-sdk/avds"
tools/test-sdk/emulator/emulator -avd redexter28 -port 5580 -no-window -no-audio -no-snapshot -no-boot-anim -gpu swiftshader_indirect -accel on -cores 2 -memory 1024 -camera-back none -camera-front none
```

After boot, in the build terminal run the following once per fresh output directory.

```sh
.venv/bin/python examples/eval/device.py runs/eval-next
```

The test checks the latest visible result for every expression, saves UI XML, screenshots and crash logs and writes device/report.json. Passing these checks covers the selected expressions only.
