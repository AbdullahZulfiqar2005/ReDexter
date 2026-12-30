"""GPU-only Colab worker. Load once, then call infer for each pending method."""
import importlib
import json
import os
import re
import time

import torch
import transformers
from transformers import AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig

MODEL = os.environ.get("REDEXTER_MODEL", "Qwen/Qwen2.5-Coder-7B-Instruct")
REVISION = os.environ.get(
    "REDEXTER_REVISION",
    "c03e6d358207e414f1eca0bb1891e29f1db0e242" if MODEL == "Qwen/Qwen2.5-Coder-7B-Instruct" else "main",
)
if not torch.cuda.is_available():
    raise RuntimeError("Select a Colab GPU runtime. CPU inference is disabled.")
importlib.invalidate_caches()
vram_gb = torch.cuda.get_device_properties(0).total_memory / (1024 ** 3)
if any(tag in MODEL for tag in ("32B", "72B")) and vram_gb < 20.0:
    MODEL = "Qwen/Qwen2.5-Coder-14B-Instruct"
    REVISION = "main"
req_bf16_gb = 75.0 if any(tag in MODEL for tag in ("32B", "72B")) else (36.0 if "14B" in MODEL else 20.0)
tokenizer = AutoTokenizer.from_pretrained(MODEL, revision=REVISION)
if vram_gb >= req_bf16_gb:
    quant = "bfloat16"
    model = AutoModelForCausalLM.from_pretrained(
        MODEL, revision=REVISION, device_map={"": 0}, torch_dtype=torch.bfloat16,
    ).eval()
else:
    quant = "nf4"
    model = AutoModelForCausalLM.from_pretrained(
        MODEL, revision=REVISION, device_map={"": 0},
        quantization_config=BitsAndBytesConfig(load_in_4bit=True, bnb_4bit_quant_type="nf4",
                                                bnb_4bit_compute_dtype=torch.float16),
        torch_dtype=torch.float16,
    ).eval()
metadata = dict(model=MODEL, revision=REVISION, gpu=torch.cuda.get_device_name(0),
                torch=str(torch.__version__), transformers=transformers.__version__,
                quantization=quant, max_input=8192, max_output=2048, do_sample=False)
print(json.dumps(metadata), flush=True)


def infer(request):
    messages = [{"role": role, "content": request[role + "_prompt"]} for role in ("system", "user")]
    prompt = tokenizer.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
    inputs = tokenizer(prompt, add_special_tokens=False, return_tensors="pt")
    size = int(inputs.input_ids.shape[1])
    if size > metadata["max_input"]:
        return dict(request_id=request["request_id"], arm=request["arm"], source_hash=request["source_hash"],
                    replacement_method="", explanation=f"error: prompt_exceeds_max_input ({size} > {metadata['max_input']})",
                    input_tokens=size, output_tokens=0, latency_seconds=0.0,
                    model_id=MODEL + "@" + REVISION)
    inputs = inputs.to("cuda:0")
    start = time.monotonic()
    try:
        with torch.inference_mode():
            tokens = model.generate(**inputs, do_sample=False, max_new_tokens=metadata["max_output"],
                                    pad_token_id=tokenizer.eos_token_id)[0, size:]
        text = tokenizer.decode(tokens, skip_special_tokens=True).strip()
        match = re.search(r"```(?:json|java)?\s*(.*?)```", text, re.S)
        candidate = match.group(1).strip() if match else text
        try:
            obj = json.loads(candidate)
            if isinstance(obj.get("old_snippet"), str) and isinstance(obj.get("new_snippet"), str):
                replacement = json.dumps({"old_snippet": obj["old_snippet"], "new_snippet": obj["new_snippet"]})
                explanation = str(obj.get("explanation", ""))
            else:
                replacement = obj["replacement_method"]
                if not isinstance(replacement, str):
                    raise TypeError
                explanation = str(obj.get("explanation", ""))
        except (ValueError, TypeError, KeyError):
            replacement, explanation = candidate, "raw model output"
        out_len = len(tokens)
    except Exception as exc:
        replacement = ""
        explanation = f"error: inference_exception ({type(exc).__name__}: {str(exc)[:180]})"
        out_len = 0
    return dict(request_id=request["request_id"], arm=request["arm"], source_hash=request["source_hash"],
                replacement_method=replacement, explanation=explanation, input_tokens=size,
                output_tokens=out_len, latency_seconds=round(time.monotonic() - start, 3),
                model_id=MODEL + "@" + REVISION)


def chat_infer(payload):
    """Multi-tool agent chat turn: takes {'messages': [...]} and returns {'text', 'input_tokens', 'output_tokens'}."""
    messages = [dict(x) for x in payload["messages"]]
    # Preserve the policy and latest compiler observation. Drop whole old turns first.
    while True:
        prompt = tokenizer.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
        inputs = tokenizer(prompt, add_special_tokens=False, return_tensors="pt")
        size = int(inputs.input_ids.shape[1])
        if size <= metadata["max_input"] or len(messages) < 4:
            break
        messages = messages[:1] + messages[3:]
    if size > metadata["max_input"] and len(messages) >= 2:
        tokens = tokenizer.encode(messages[-1]["content"], add_special_tokens=False)
        messages = [messages[0], {"role": "user", "content": tokenizer.decode(tokens[:3400]) +
                    "\n[context shortened, use read_file]\n" + tokenizer.decode(tokens[-2400:])}]
        prompt = tokenizer.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
        inputs = tokenizer(prompt, add_special_tokens=False, return_tensors="pt")
        size = int(inputs.input_ids.shape[1])
    if size > metadata["max_input"]:
        return dict(text='{"tool": "compile"}', input_tokens=size, output_tokens=0, error="prompt_exceeds_max_input")
    inputs = inputs.to("cuda:0")
    start = time.monotonic()
    with torch.inference_mode():
        tokens = model.generate(**inputs, do_sample=False, max_new_tokens=1536,
                                pad_token_id=tokenizer.eos_token_id)[0, size:]
    text = tokenizer.decode(tokens, skip_special_tokens=True).strip()
    return dict(text=text, input_tokens=size, output_tokens=len(tokens),
                latency_seconds=round(time.monotonic() - start, 3), model_id=MODEL + "@" + REVISION)
