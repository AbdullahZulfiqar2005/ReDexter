"""Read a coding question from stdin. Emit one local, auditable generation as JSON."""
import json
import sys
import time

from llama_cpp import Llama


def main():
    prompt = sys.stdin.read()
    model = Llama(model_path=sys.argv[1], n_ctx=4096, n_threads=2, n_batch=256,
                  chat_format="chatml", seed=42, verbose=False)
    start = time.monotonic()
    result = model.create_chat_completion(
        messages=[
            {"role": "system", "content": "You repair Java recovered from Android DEX. Return only the requested Java code. No markdown or explanation."},
            {"role": "user", "content": prompt},
        ],
        max_tokens=96, temperature=0,
    )
    print(json.dumps({"prompt": prompt, "answer": result["choices"][0]["message"]["content"],
                      "usage": result["usage"], "seconds": round(time.monotonic() - start, 2)}))


if __name__ == "__main__":
    main()
