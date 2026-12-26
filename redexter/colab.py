"""Only the remote notebook loads model weights. Exchange newline-delimited JSON."""
import json
import subprocess
from dataclasses import asdict
from pathlib import Path

from redexter.repair.prompts import RepairResponse


class Colab:
    def __init__(self, python, out, use_cli: bool = False):
        self.python = python
        self.out = out
        self.use_cli = use_cli
        self.proc = None

    def _read(self):
        line = self.proc.stdout.readline()
        if not line:
            raise RuntimeError("Colab disconnected. Resume using the same output directory.")
        return json.loads(line)

    def _ensure_started(self):
        if self.proc is None:
            script = "notebooks/connect_cli.py" if self.use_cli else "notebooks/connect.py"
            bridge = Path(__file__).resolve().parents[1] / script
            self.proc = subprocess.Popen([self.python, str(bridge)], stdin=subprocess.PIPE,
                                         stdout=subprocess.PIPE, text=True)
            metadata = self._read()
            if not metadata.get("gpu"):
                raise RuntimeError("Missing Colab GPU metadata")
            self.out.mkdir(parents=True, exist_ok=True)
            (self.out / "runtime.json").write_text(json.dumps(metadata, indent=2))

    def __call__(self, request):
        self._ensure_started()
        self.proc.stdin.write(json.dumps(asdict(request)) + "\n")
        self.proc.stdin.flush()
        return RepairResponse(**self._read())

    def chat(self, messages: list[dict[str, str]]) -> dict:
        self._ensure_started()
        self.proc.stdin.write(json.dumps({"messages": messages}) + "\n")
        self.proc.stdin.flush()
        return self._read()

    def close(self):
        if self.proc is not None:
            self.proc.stdin.close()
            try:
                self.proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                self.proc.terminate()
