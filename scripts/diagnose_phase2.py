"""Print a Colab-only follow-up job for the specified pilot directory."""
import re
import sys

from scripts.prepare_phase2 import ROOT

if __name__ == "__main__":
    path = sys.argv[1]
    if not re.fullmatch(r"/content/pilot-[a-zA-Z0-9_-]+", path):
        raise ValueError("expected the fresh pilot directory")
    print((ROOT / "benchmarks/phase2/diagnose.py").read_text())
    print(f"import sys\nfolder = Path({path!r})\nsys.path.insert(0, str(folder))\ndiagnose(folder)")
