"""Stage a private transfer archive without builds, credentials or unrelated files."""
import argparse
import base64
import io
from pathlib import Path
import json
import os
import zipfile

ROOT = Path(__file__).resolve().parents[1]


def write_pilot(paths, receipt):
    """Embed only the source, manifests, wrapper and private license receipt."""
    payload = io.BytesIO()
    with zipfile.ZipFile(payload, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for path in paths:
            if path.is_symlink() or not path.resolve().is_relative_to(ROOT):
                raise ValueError(path)
            archive.write(path, path.relative_to(ROOT))
        archive.write(receipt, "runs/colab-input/licenses/android-sdk-license")
    encoded = base64.b64encode(payload.getvalue()).decode("ascii")
    code = f'''import base64, io, subprocess, sys, tempfile, zipfile
from google.colab import files
work = tempfile.mkdtemp(prefix="redexter-pilot-", dir="/content")
with zipfile.ZipFile(io.BytesIO(base64.b64decode("{encoded}"))) as bundle:
    bundle.extractall(work)
subprocess.run([sys.executable, "-u", "-m", "scripts.colab_pilot"], cwd=work, check=True)
files.download("/content/redexter-transfer/reports.zip")
'''
    intro = """# ReDexter · Six new apps
Run all in a fresh private CPU runtime with no Drive mount or secrets. This notebook
includes your SDK license receipt and project source. Keep it private.

The cell downloads the Android tools and six pinned F-Droid APKs, runs deterministic
reconstruction with no model, and downloads a compact report ZIP. Rerun in this
runtime to resume. Successful source ZIPs and rebuilt APKs stay under
`/content/redexter-transfer` until the runtime is deleted. No device tests run.
"""
    doc = dict(nbformat=4, nbformat_minor=4, metadata={"kernelspec": {
        "name": "python3", "display_name": "Python 3", "language": "python"}},
        cells=[dict(cell_type="markdown", metadata={}, source=intro.splitlines(True)),
               dict(cell_type="code", metadata={"cellView": "form"}, execution_count=None,
                    outputs=[], source=["#@title Run the six-app pilot and download reports\n", *code.splitlines(True)])])
    notebook = ROOT / "runs/redexter-pilot.ipynb"
    notebook.write_text(json.dumps(doc, indent=1))
    print(notebook)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pilot", action="store_true", help="Prepare the private agent-free Colab notebook")
    args = parser.parse_args()
    archive = ROOT / "runs/redexter-colab-v4.zip"
    archive.parent.mkdir(exist_ok=True)
    paths = list((ROOT / "redexter").rglob("*.py"))
    paths += [ROOT / f for f in ("notebooks/worker.py", "scripts/colab_batch.py", "scripts/agent_reply.py",
                                "scripts/colab_rebuild.py", "manifests/development_25.json",
                                "fixtures/Counter/gradlew", "fixtures/Counter/gradlew.bat")]
    paths += list((ROOT / "fixtures/Counter/gradle/wrapper").glob("gradle-wrapper.*"))
    locations = (os.environ.get("ANDROID_HOME"), os.environ.get("ANDROID_SDK_ROOT"), "/opt/android-sdk")
    # Include only the existing SDK license receipt for the user's own runtime.
    receipts = [Path(x) / "licenses/android-sdk-license" for x in locations if x]
    receipt = next((f for f in receipts if f.is_file()), None)
    if receipt is None:
        raise RuntimeError("No existing Android SDK license receipt was found")
    if args.pilot:
        paths += [ROOT / f for f in ("scripts/colab_pilot.py", "scripts/diagnostic_overlap.py",
                                     "manifests/transfer_6.json")]
        return write_pilot(paths, receipt)
    paths += [ROOT / f for f in ("docs/legacy/COLAB_HANDOFF.md", "manifests/iteration2_preflight.json",
                                "tools/jadx/lib/jadx-1.5.7-all.jar", "tools/apktool/apktool.jar")]
    paths += [ROOT / r["apk"] for r in json.loads((ROOT / "manifests/development_25.json").read_text())]
    with zipfile.ZipFile(archive.with_suffix(".tmp"), "w", compression=zipfile.ZIP_STORED) as z:
        for path in paths:
            if path.is_symlink() or not path.resolve().is_relative_to(ROOT):
                raise ValueError(path)
            z.write(path, path.relative_to(ROOT))
        z.write(receipt, "runs/colab-input/licenses/android-sdk-license")
    archive.with_suffix(".tmp").replace(archive)
    print(archive)


if __name__ == "__main__":
    main()
