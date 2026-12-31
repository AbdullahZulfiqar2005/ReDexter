"""Hosted-only build and per-arm evidence. Execute from the repository root."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import zipfile

from .adapter import Blocked, translate

APP = Path("benchmarks/fare")
OUT = Path("evidence")
CONFIG = json.loads((APP / "protocol.json").read_text())


def run(*args):
    subprocess.run(list(map(str, args)), check=True, timeout=120)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def resources(apk):
    with zipfile.ZipFile(apk) as z:
        return {n: sha(z.read(n)) for n in z.namelist()
                if not n.startswith("META-INF/") and n != "classes.dex"}


def tool(name, action, inp, out):
    run("java", "-cp", "/usr/share/java/*", "org.jf." + name + ".Main",
        action, "--api", "28", inp, "-o", out)


def package(root, name, dex, base, record):
    record["stage"] = "package"
    work = root / name
    unsigned = work / "unsigned.apk"
    apk = OUT / (name + ".apk")
    with zipfile.ZipFile(base) as src, zipfile.ZipFile(unsigned, "w") as dst:
        for entry in src.infolist():
            if entry.filename != "classes.dex" and not entry.filename.startswith("META-INF/"):
                dst.writestr(entry, src.read(entry))
        dst.write(dex, "classes.dex")
    run("zipalign", "-f", "4", unsigned, work / "aligned.apk")
    record["package"] = "passed"
    record["stage"] = "sign"
    run("apksigner", "sign", "--ks", root / "key.p12", "--ks-pass", "env:KEY_PASS",
        "--out", apk, work / "aligned.apk")
    run("apksigner", "verify", apk)
    record["sign"] = "passed"
    record["stage"] = "payload"
    record["payload"] = resources(apk)
    if (record["payload"] != resources(base)
            or not {"resources.arsc", "AndroidManifest.xml"} <= set(record["payload"])):
        raise ValueError("resource or manifest drift")
    with zipfile.ZipFile(apk) as z:
        recovered = z.read("classes.dex")
    if recovered != dex.read_bytes():
        raise ValueError("packaged DEX drift")
    record.update(apk_sha256=sha(apk.read_bytes()), dex_sha256=sha(recovered))
    return recovered


def build_original(root):
    jar = Path(os.environ["ANDROID_HOME"]) / "platforms/android-35/android.jar"
    base = root / "resources.apk"
    classes = root / "classes"
    classes.mkdir()
    run("aapt", "package", "-f", "-M", APP / "AndroidManifest.xml", "-S", APP / "res",
        "-I", jar, "-F", base, "-J", root, "--auto-add-overlay")
    run("javac", "-g:none", "--release", "8", "-classpath", jar, "-d", classes,
        *sorted((APP / "src").rglob("*.java")), *root.rglob("R.java"))
    run("d8", "--min-api", "23", "--lib", jar, "--output", root / "original",
        *sorted(classes.rglob("*.class")))
    return base


def main():
    if os.environ.get("RUNNER_ENVIRONMENT") != "github-hosted":
        raise SystemExit("Hosted benchmark only")
    root = Path(os.environ["RUNNER_TEMP"]) / "fare"
    root.mkdir()
    OUT.mkdir(exist_ok=True)
    run("keytool", "-genkeypair", "-keystore", root / "key.p12", "-storepass:env", "KEY_PASS",
        "-keypass:env", "KEY_PASS", "-alias", "demo", "-keyalg", "RSA", "-keysize", "2048",
        "-validity", "7", "-dname", "CN=Disposable Fixture")
    original = OUT / "original.apk"
    source = root / "input"
    recovered = root / "original.dex"
    results = {}
    for name in ("original", "package", "smali", "noop", *CONFIG["edits"], "negative"):
        record = results[name] = {"stage": "build"}
        try:
            work = root / name
            work.mkdir()
            dex = work / "classes.dex"
            if name == "original":
                base = build_original(root)
                recovered.write_bytes(package(root, name, dex, base, record))
            elif name == "package":
                package(root, name, recovered, original, record)
            else:
                record["stage"] = "decode"
                if name == "smali":
                    source.mkdir()
                    tool("baksmali", "disassemble", recovered, source / "smali")
                if not list(source.rglob("*.smali")):
                    raise ValueError("no disassembly")
                record["decode"] = "passed"
                src = source
                if name != "smali":
                    req = CONFIG["negative"] if name == "negative" else CONFIG["edits"].get(name)
                    request = {k: req[k] for k in ("method", "from", "to")} if req else None
                    src = work / "output"
                    translate(source, work / "project", src, record, CONFIG["owner"], request)
                record["stage"] = "assembly"
                tool("smali", "assemble", src / "smali", dex)
                record["assembly"] = "passed"
                package(root, name, dex, original, record)
            record.update(status="passed", stage="built")
        except Exception as exc:
            record.update(status="blocked" if isinstance(exc, Blocked) else "failed", error=str(exc))
        (OUT / "build.json").write_text(json.dumps(results, indent=2) + "\n")
        print(name, record, flush=True)
    if results["original"]["status"] != "passed":
        raise SystemExit("original build failed")


if __name__ == "__main__":
    main()
