"""Antigravity entry point. Run inside an isolated Google Colab runtime."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
CACHE = Path("/content/redexter-cache")
JADX = "31d8d8add65e5c7fcc130c9acc006a45466a1345155d722fb6577e0975136ecf"
APKTOOL = "dbf930b076c6b9be08d57c449cacefc3bdd6b71ebd59b3066fc0e1f5b14f9423"


def run(*args):
    subprocess.run(list(map(str, args)), check=True, stdin=subprocess.DEVNULL)


def download(url, path):
    partial = path.with_suffix(".part")
    run("curl", "-fsSL", "--retry", "3", "--max-time", "600", url, "-o", partial)
    partial.replace(path)


def checksum(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for data in iter(lambda: stream.read(1048576), b""):
            digest.update(data)
    return digest.hexdigest()


def java_tools():
    home = Path("/usr/lib/jvm/java-17-openjdk-amd64")
    if not (home / "bin/javac").exists():
        run("apt-get", "-qq", "update")
        run("apt-get", "-qq", "install", "-y", "openjdk-17-jdk-headless")
    os.environ["JAVA_HOME"] = str(home)
    os.environ["PATH"] = f"{CACHE}:{home}/bin:" + os.environ["PATH"]
    jars = {
        "jadx": (ROOT / "tools/jadx/lib/jadx-1.5.7-all.jar", JADX,
                 "https://github.com/skylot/jadx/releases/download/v1.5.7/jadx-1.5.7.zip"),
        "apktool": (ROOT / "tools/apktool/apktool.jar", APKTOOL,
                    "https://github.com/iBotPeaches/Apktool/releases/download/v3.0.3/apktool_3.0.3.jar"),
    }
    for name, (local, sha, url) in jars.items():
        jar = CACHE / f"{name}.jar"
        if not jar.exists() or checksum(jar) != sha:
            if local.is_file():
                shutil.copyfile(local, jar)
            elif name == "jadx":
                archive = CACHE / "jadx.zip"
                download(url, archive)
                with zipfile.ZipFile(archive) as z, z.open("lib/" + local.name) as source, jar.open("wb") as dest:
                    shutil.copyfileobj(source, dest)
            else:
                download(url, jar)
        if checksum(jar) != sha:
            raise ValueError(f"Checksum mismatch for {name}")
        launcher = CACHE / name
        flags = f"-classpath {jar} jadx.cli.JadxCLI" if name == "jadx" else f"-jar {jar}"
        launcher.write_text(f'#!/bin/sh\nexec java -Xmx4g {flags} "$@"\n')
        launcher.chmod(0o755)


def android_sdk():
    sdk = CACHE / "sdk"
    manager = sdk / "cmdline-tools/latest/bin/sdkmanager"
    for src in [ROOT / "runs/colab-input/licenses", Path(os.getenv("ANDROID_HOME") or "/opt/android-sdk") / "licenses"]:
        if (src / "android-sdk-license").exists():
            (sdk / "licenses").mkdir(exist_ok=True, parents=True)
            shutil.copyfile(src / "android-sdk-license", sdk / "licenses/android-sdk-license")
            break
    os.environ.update(ANDROID_HOME=str(sdk), ANDROID_SDK_ROOT=str(sdk))
    if not manager.exists():
        archive = CACHE / "sdk-tools.zip"
        download("https://dl.google.com/android/repository/commandlinetools-linux-11076708_latest.zip", archive)
        with tempfile.TemporaryDirectory(dir=CACHE) as td:
            run("unzip", "-q", archive, "-d", td)
            manager.parents[2].mkdir(parents=True, exist_ok=True)
            shutil.move(str(Path(td) / "cmdline-tools"), str(manager.parents[1]))
    expected = {"platforms;android-35": "platforms/android-35/android.jar",
                "platforms;android-36": "platforms/android-36/android.jar",
                "build-tools;34.0.0": "build-tools/34.0.0/aapt2",
                "build-tools;35.0.0": "build-tools/35.0.0/aapt2",
                "platform-tools": "platform-tools/adb"}
    missing = [k for k, v in expected.items() if not (sdk / v).exists()]
    if missing:
        run(manager, f"--sdk_root={sdk}", *missing)
        if any(not (sdk / name).exists() for name in expected.values()):
            raise RuntimeError("SDK incomplete. Check SDK download logs and previously accepted Android SDK licenses.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("apk", type=Path)
    parser.add_argument("--out", type=Path, default=Path("/content/redexter-results-v4"))
    parser.add_argument("--steps", type=int, default=120)
    parser.add_argument("--seconds", type=int, default=3600)
    parser.add_argument("--backend", choices=["qwen", "antigravity"], default="qwen")
    parser.add_argument("--resources-only", action="store_true")
    args = parser.parse_args()
    if not Path("/content").is_dir() or not any(k.startswith("COLAB_") for k in os.environ):
        parser.error("Colab only. No installations or builds started.")
    apk = args.apk.resolve(strict=True)
    out = args.out.resolve()
    if args.steps < 0 or args.seconds < 1:
        parser.error("Invalid repair budget")
    os.chdir(ROOT)
    CACHE.mkdir(exist_ok=True)
    os.environ["PYTHONNOUSERSITE"] = "1"
    manifest = json.loads((ROOT / "manifests/development_25.json").read_text())
    for row in manifest:
        if Path(row["apk"]).name == apk.name and checksum(apk) != row["sha256"]:
            raise ValueError(f"Development APK hash mismatch: {apk.name}")
    java_tools()
    android_sdk()
    py = CACHE / "env/bin/python"
    if not py.exists():
        run(sys.executable, "-m", "venv", "--without-pip", "--system-site-packages", CACHE / "env")
    requirements = ["tree-sitter==0.25.2", "tree-sitter-java==0.23.5"]
    if args.steps and not args.resources_only and args.backend == "qwen":
        requirements.extend(["transformers==4.57.3", "accelerate>=1.0,<2", "bitsandbytes>=0.45,<1"])
    run(py, "-m", "pip", "install", "-q", *requirements)
    os.execv(py, [str(py), "-m", "redexter.rebuild", str(apk), "--out", str(out),
                  "--steps", str(args.steps), "--seconds", str(args.seconds), "--backend", args.backend,
                  *(["--resources-only"] if args.resources_only else [])])


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(json.dumps({"status": "setup_failed", "error": str(exc)}), file=sys.stderr)
        raise SystemExit(2)
