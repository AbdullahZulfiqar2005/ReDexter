"""Zero-browser Colab GPU bridge using official google-colab-cli (`colab new / exec / stop`).

Supports two backends via `REDEXTER_BACKEND`:
- `ollama` (default for fast agent runs): installs/runs Ollama on Colab GPU (`qwen2.5-coder:32b`
  on L4/A100 or `qwen2.5-coder:14b` on T4) with ~20s model pull, 5x faster GGUF CUDA inference,
  and native JSON-mode tool calling.
- `transformers` (used for pinned HF ablation runs): runs `notebooks/worker.py`.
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


def _init_ollama_session(colab_bin: str, session: str) -> dict:
    explicit_model = os.environ.get("REDEXTER_OLLAMA_MODEL", "")
    init_code = f"""
import json, os, shutil, subprocess, time, urllib.request
import torch

if not torch.cuda.is_available():
    raise RuntimeError("Colab GPU required for Ollama.")
gpu_name = torch.cuda.get_device_name(0)
vram_gb = torch.cuda.get_device_properties(0).total_memory / (1024 ** 3)
model_tag = {explicit_model!r} or ("qwen2.5-coder:32b" if vram_gb >= 20.0 else "qwen2.5-coder:14b")

if not shutil.which("ollama"):
    subprocess.run("apt-get update -qq && apt-get install -y -qq zstd pciutils", shell=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    p = subprocess.run("curl -fsSL https://ollama.com/install.sh | sh", shell=True, capture_output=True, text=True)
    if p.returncode != 0 and not shutil.which("ollama"):
        raise RuntimeError(f"ollama install failed ({{p.returncode}}): {{(p.stderr or p.stdout)[-400:]}}")

def _ollama_up():
    try:
        with urllib.request.urlopen("http://127.0.0.1:11434/api/tags", timeout=2) as r:
            return r.status == 200
    except Exception:
        return False

if not _ollama_up():
    env = dict(os.environ, OLLAMA_HOST="127.0.0.1:11434", OLLAMA_KEEP_ALIVE="30m")
    subprocess.Popen(["ollama", "serve"], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(30):
        if _ollama_up():
            break
        time.sleep(1)

if not _ollama_up():
    raise RuntimeError("ollama serve failed to start on Colab.")

subprocess.check_call(["ollama", "pull", model_tag], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

REDEXTER_OLLAMA_MODEL = model_tag
metadata = dict(
    backend="ollama",
    model=model_tag,
    gpu=gpu_name,
    vram_gb=round(vram_gb, 1),
    quantization="gguf_q4_k_m",
    do_sample=False,
)

def ollama_chat_infer(payload):
    t0 = time.monotonic()
    body = json.dumps({{
        "model": REDEXTER_OLLAMA_MODEL,
        "messages": payload["messages"],
        "stream": False,
        "format": "json",
        "options": {{"temperature": float(payload.get("temperature", 0.15)), "num_ctx": 12288, "num_predict": 1536}},
    }}).encode("utf-8")
    req = urllib.request.Request(
        "http://127.0.0.1:11434/api/chat",
        data=body,
        headers={{"Content-Type": "application/json"}},
    )
    with urllib.request.urlopen(req, timeout=300) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    msg = data.get("message", {{}}).get("content", "").strip()
    return dict(
        text=msg,
        input_tokens=int(data.get("prompt_eval_count", 0)),
        output_tokens=int(data.get("eval_count", 0)),
        latency_seconds=round(time.monotonic() - t0, 3),
        model_id="ollama:" + REDEXTER_OLLAMA_MODEL,
    )

print(json.dumps(metadata), flush=True)
"""
    init_out = _run_colab(colab_bin, ["exec", "-s", session, "--timeout", "600"], timeout=660, stdin_text=init_code)
    return _extract_last_json_line(init_out)


def main() -> None:
    colab_bin = _find_colab_bin()
    session = os.environ.get("REDEXTER_COLAB_SESSION", "redexter")
    backend = os.environ.get("REDEXTER_BACKEND", "transformers").lower()
    gpu = os.environ.get("REDEXTER_COLAB_GPU", "L4")
    keep_alive = os.environ.get("REDEXTER_COLAB_KEEP_ALIVE", "0") == "1"

    sessions_out = subprocess.run([colab_bin, "sessions"], capture_output=True, text=True).stdout
    created = False
    if session not in sessions_out:
        gpu_order = [gpu] + [g for g in ("L4", "A100", "T4") if g != gpu]
        last_err = None
        for candidate_gpu in gpu_order:
            # Fast timeout on scarce GPUs (L4/A100), longer on T4
            alloc_timeout = 45 if candidate_gpu in ("L4", "A100") else 120
            try:
                _run_colab(colab_bin, ["new", "-s", session, "--gpu", candidate_gpu], timeout=alloc_timeout)
                created = True
                break
            except Exception as exc:
                last_err = exc
        if not created:
            raise RuntimeError(f"Could not allocate any Colab GPU ({gpu_order}): {last_err}")

    try:
        if backend == "ollama":
            meta = _init_ollama_session(colab_bin, session)
            print(json.dumps(meta), flush=True)
            for line in sys.stdin:
                if not line.strip():
                    continue
                payload = base64.b64encode(zlib.compress(line.encode("utf-8"))).decode("ascii")
                req_code = (
                    "import base64, json, zlib\n"
                    f"_req = json.loads(zlib.decompress(base64.b64decode('{payload}')))\n"
                    "_out = ollama_chat_infer(_req)\n"
                    "print(json.dumps(_out), flush=True)\n"
                )
                ans_out = _run_colab(colab_bin, ["exec", "-s", session, "--timeout", "300"], timeout=360, stdin_text=req_code)
                ans = _extract_last_json_line(ans_out)
                print(json.dumps(ans), flush=True)
        else:
            worker_path = Path(__file__).with_name("worker.py")
            _run_colab(colab_bin, ["upload", "-s", session, str(worker_path), "/content/redexter_worker.py"], timeout=120)
            model_name = os.environ.get("REDEXTER_MODEL", "Qwen/Qwen2.5-Coder-7B-Instruct")
            model_rev = os.environ.get("REDEXTER_REVISION", "")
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
