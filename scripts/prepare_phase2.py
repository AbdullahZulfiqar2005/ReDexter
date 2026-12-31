"""Generate a self-contained Colab job from the frozen Git revision."""
import base64
import hashlib
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1]
FREEZE = "da9c5a9f620fe8e01820ff874bfc3a07659756e5"
PROTOCOL = "benchmarks/phase2/protocol.json"


def job():
    def git(*args):
        return subprocess.check_output(["git", *args], cwd=ROOT)

    revision = git("rev-parse", FREEZE).decode().strip()
    paths = git("ls-tree", "-r", "--name-only", revision, "benchmarks/colab",
                "redexter/rsmali").decode().splitlines()
    files = ["benchmarks/__init__.py", "redexter/__init__.py", PROTOCOL]
    files.extend(p for p in paths if p.endswith(".py"))
    payload = git("archive", "--format=zip", revision, "--", *files)
    return (f"REVISION = {revision!r}\nPAYLOAD = {base64.b64encode(payload)!r}\n"
            f"SHA = {hashlib.sha256(payload).hexdigest()!r}\n"
            + (ROOT / "benchmarks/phase2/run.py").read_text() + "\nrun(REVISION, PAYLOAD, SHA)\n")


if __name__ == "__main__":
    dest = ROOT / "runs/phase2/job.py"
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(job())
    print(dest)
