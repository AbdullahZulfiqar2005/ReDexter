"""Zero-browser Colab GPU bridge using official google-colab-cli (`colab new / exec / stop`).

Reads newline-delimited RepairRequest JSON on stdin, executes `infer(req)` on a remote
Colab GPU kernel (L4 by default), prints RepairResponse JSON on stdout, and stops the
remote GPU runtime cleanly on exit so no Compute Units are wasted.
"""

from __future__ import annotations

import base64
import json
import os
import shutil
import subprocess
import sys
import zlib
from pathlib import Path


def _find_colab_bin() -> str:
    found = shutil.which("colab")
    if found:
        return found
    candidate = Path.home() / ".local/bin/colab"
    if candidate.is_file():
        return str(candidate)
    raise RuntimeError("google-colab-cli (`colab`) not found. Install with `uv tool install google-colab-cli`.")


def _run_colab(colab_bin: str, args: list[str], timeout: int = 1200, stdin_text: str | None = None) -> str:
    proc = subprocess.run(
        [colab_bin, *args],
        input=stdin_text,
        capture_output=True,
        text=True,
        timeout=timeout,
    )
    if proc.returncode != 0:
        raise RuntimeError(
            f"colab {' '.join(args[:3])} failed (exit {proc.returncode}): "
            f"{(proc.stderr or proc.stdout).strip()[:400]}"
        )
    return proc.stdout.strip()


def _extract_last_json_line(output: str) -> dict:
    for line in reversed(output.splitlines()):
        s = line.strip()
        if s.startswith("{") and s.endswith("}"):
            return json.loads(s)
    raise RuntimeError(f"Expected JSON line from Colab kernel, got: {output[-300:]!r}")


def main() -> None:
    colab_bin = _find_colab_bin()
    session = os.environ.get("REDEXTER_COLAB_SESSION", "redexter")
    gpu = os.environ.get("REDEXTER_COLAB_GPU", "L4")
    keep_alive = os.environ.get("REDEXTER_COLAB_KEEP_ALIVE", "0") == "1"

    # Reuse existing session if already active, else create a new GPU session with automatic fallback
    sessions_out = subprocess.run([colab_bin, "sessions"], capture_output=True, text=True).stdout
    created = False
    if session not in sessions_out:
        gpu_order = [gpu] + [g for g in ("L4", "A100", "T4") if g != gpu]
        last_err = None
        for candidate_gpu in gpu_order:
            try:
                _run_colab(colab_bin, ["new", "-s", session, "--gpu", candidate_gpu], timeout=180)
                created = True
                break
            except Exception as exc:
                last_err = exc
        if not created:
            raise RuntimeError(f"Could not allocate any Colab GPU ({gpu_order}): {last_err}")

    try:
        worker_path = Path(__file__).with_name("worker.py")
        _run_colab(colab_bin, ["upload", "-s", session, str(worker_path), "/content/redexter_worker.py"], timeout=120)
        model_name = os.environ.get("REDEXTER_MODEL", "Qwen/Qwen2.5-Coder-7B-Instruct")
        model_rev = os.environ.get("REDEXTER_REVISION", "")
        # Load model once into the persistent kernel (skip reload if already loaded with same model)
        init_code = (
            "import importlib, json, os, subprocess, sys\n"
            f"os.environ['REDEXTER_MODEL'] = {model_name!r}\n"
            + (f"os.environ['REDEXTER_REVISION'] = {model_rev!r}\n" if model_rev else "")
            + "if globals().get('MODEL') == os.environ['REDEXTER_MODEL'] and 'model' in globals() and 'chat_infer' in globals():\n"
            "    print(json.dumps(metadata), flush=True)\n"
            "else:\n"
            "    import torch\n"
            "    vram = (torch.cuda.get_device_properties(0).total_memory / (1024**3)) if torch.cuda.is_available() else 0\n"
            "    m = os.environ['REDEXTER_MODEL']\n"
            "    req_bf16 = 75.0 if any(t in m for t in ('32B','72B')) else (36.0 if '14B' in m else 20.0)\n"
            "    need_bnb = vram < req_bf16\n"
            "    if need_bnb:\n"
            "        subprocess.check_call([sys.executable, '-m', 'pip', 'install', '-q', '-U', 'bitsandbytes>=0.46.1', 'accelerate'])\n"
            "        importlib.invalidate_caches()\n"
            "    exec(open('/content/redexter_worker.py').read(), globals())\n"
        )
        init_out = _run_colab(colab_bin, ["exec", "-s", session, "--timeout", "900"], timeout=960, stdin_text=init_code)
        meta = _extract_last_json_line(init_out)
        print(json.dumps(meta), flush=True)

        for line in sys.stdin:
            if not line.strip():
                continue
            payload = base64.b64encode(zlib.compress(line.encode("utf-8"))).decode("ascii")
            req_code = (
                "import base64, json, zlib\n"
                f"_req = json.loads(zlib.decompress(base64.b64decode('{payload}')))\n"
                "_out = chat_infer(_req) if 'messages' in _req else infer(_req)\n"
                "print(json.dumps(_out), flush=True)\n"
            )
            ans_out = _run_colab(colab_bin, ["exec", "-s", session, "--timeout", "600"], timeout=660, stdin_text=req_code)
            ans = _extract_last_json_line(ans_out)
            print(json.dumps(ans), flush=True)
    finally:
        if created and not keep_alive:
            subprocess.run([colab_bin, "stop", "-s", session], capture_output=True, text=True, timeout=60)


if __name__ == "__main__":
    main()
