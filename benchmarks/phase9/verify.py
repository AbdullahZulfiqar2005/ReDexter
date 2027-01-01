"""Recheck the four signed private follow-ups without relying on an export success flag."""
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import zipfile

from benchmarks.colab.inputs import digest, inspect_zip
from benchmarks.phase8.trial import score, validate
from redexter.rsmali.parser import parse
from redexter.rsmali.partial import literals
from redexter.rsmali.references import decode_string
from .compare import PIN
from .summarize import read


def check_class(original, compiled, edit):
    """Allow a different spelling only inside the one changed token."""
    def sites(source):
        doc = parse(source)
        method = next(m for m in doc.methods if m.identity == edit["method"])
        return literals(doc, method, for_review=True)

    def locate(source, value):
        matches = [(n, span, t) for n, (span, t) in sites(source).items()
                   if decode_string(t) == value]
        if len(matches) != 1:
            raise ValueError("missing or ambiguous target")
        return matches[0]

    old_line, span, _ = locate(original, edit["from"])
    new_line, _, token = locate(compiled, edit["to"])
    intended = original[:span.start] + token.encode() + original[span.end:]
    if old_line != new_line or intended != compiled:
        raise ValueError("unexpected additional change in target class")
    expected = json.dumps(edit["to"], ensure_ascii=False)
    if token == expected:
        return "exact_token"
    if token == expected.replace("'", "\\'"):
        return "escaped_apostrophe"
    raise ValueError("unexpected string spelling")


def verify(app, result):
    name = app["id"]
    edit = app["edits"]["request"]
    apk = Path("retry", name + ".apk")
    source = Path(app["apk"])
    if digest(apk) != result["apk_sha256"] or digest(source) != app["sha256"]:
        raise ValueError("wrong APK")
    subprocess.run(["apksigner", "verify", apk], check=True, capture_output=True)
    dex, assets = inspect_zip(apk)
    if dex != result["dex"] or assets != inspect_zip(source)[1]:
        raise ValueError("payload mismatch")
    owner = edit["method"].split("->")[0]
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        def disassemble(path, arm):
            binary = root / (arm + ".dex")
            with zipfile.ZipFile(path) as archive:
                binary.write_bytes(archive.read(edit["dex"]))
            subprocess.run(["java", "-cp", "/usr/share/java/*", "org.jf.baksmali.Main",
                            "disassemble", "--api", "28", "--classes", owner, binary,
                            "-o", root / arm], check=True, capture_output=True, timeout=180)
            return (root / arm / (owner[1:-1] + ".smali")).read_bytes()

        return check_class(disassemble(source, "original"), disassemble(apk, "edited"), edit)


def main():
    import google.colab
    if Path.cwd() != Path("/content/p9") or Path("/content/drive/MyDrive").exists():
        raise RuntimeError("private Colab only")
    manifest = Path("manifest.json")
    original = read(Path("report.json"))
    score(manifest, original, PIN)
    retry = read(Path("retry/report.json"))
    targets = {a["id"]: a for a in validate(manifest)
               if original["apps"][a["id"]]["variants"]["request"]["status"] == "blocked"}
    if retry["manifest"] != PIN or retry["apps"].keys() != targets.keys():
        raise ValueError("wrong retry cohort")
    for name, app in targets.items():
        print(name[:5], verify(app, retry["apps"][name]), flush=True)


if __name__ == "__main__":
    main()
