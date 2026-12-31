"""Colab only. Start a background private trial from the prepared case bundle."""
from pathlib import Path
import os
import subprocess
import sys
import time


def main():
    import google.colab
    root = Path("/content")
    if not (root / "cases.zip").is_file() or (root / "drive/MyDrive").exists():
        raise RuntimeError("Use private Colab storage without Drive and upload cases.zip")
    src = Path(__file__).resolve().parent
    if src != root / "trial":
        raise RuntimeError("Expected /content/trial")
    boot = subprocess.Popen([sys.executable, "-u", src / "boot.py"],
                            stdout=(root / "boot.log").open("xb"), stderr=subprocess.STDOUT)
    try:
        for _ in range(240):
            if boot.poll() is not None:
                raise RuntimeError("emulator exited, see boot.log")
            if (root / "avds" / ("lite.avd" if os.environ.get("TRIAL_IMAGE") == "27" else "trial.avd") / "config.ini").exists():
                break
            time.sleep(3)
        else:
            raise RuntimeError("tool setup timeout")
        subprocess.run(["bash", src / "build.sh"], check=True)
        subprocess.run([sys.executable, "-u", src / "run.py", root / "attempt1"], check=True)
    finally:
        if boot.poll() is None:
            boot.terminate()
            try:
                boot.wait(30)
            except subprocess.TimeoutExpired:
                boot.kill()
                boot.wait()


if __name__ == "__main__":
    main()
