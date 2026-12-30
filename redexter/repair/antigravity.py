"""File exchange with an already connected Antigravity agent in the user's Colab session."""
from __future__ import annotations

import json
import os
from pathlib import Path
import time
import uuid


class AntigravityChat:
    """One active job per output folder. Never launch a model, shell or paid API."""

    def __init__(self, output: Path, job: Path, deadline: float):
        self.directory = output / "antigravity"
        self.directory.mkdir(parents=True, exist_ok=True)
        self.job = job
        self.deadline = deadline
        self.model = os.getenv("REDEXTER_AGENT_LABEL", "antigravity-unspecified")
        (job / "model.json").write_text(json.dumps(
            {"backend": "antigravity", "operator_reported_label": self.model,
             "token_usage": "not_measured"}, indent=2))

    def __call__(self, messages):
        import fcntl
        with (self.directory / ".request.lock").open("a") as lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                return {"error": "antigravity_mailbox_busy"}
            return self._exchange(messages)

    def _exchange(self, messages):
        key = uuid.uuid4().hex
        active = self.directory / "pending.json"
        reply = self.directory / f"{key}.json"
        request = dict(request_id=key, job=self.job.name, model_label=self.model,
                       input_sha256=self.job.parent.name, reply_file=str(reply), messages=messages)
        temp = self.directory / f"{key}.request"
        temp.write_text(json.dumps(request, indent=2))
        # With the request lock held, a leftover request belongs to a dead worker.
        if active.exists():
            active.replace(self.directory / f"{key}.interrupted")
        try:
            os.link(temp, active)
        except FileExistsError:
            return {"error": "antigravity_mailbox_busy"}
        finally:
            temp.unlink(missing_ok=True)
        print(f"Antigravity request {key} at {active}", flush=True)
        timeout = min(self.deadline, time.monotonic() + 300)
        try:
            while time.monotonic() < timeout:
                if reply.is_file() and not reply.is_symlink():
                    if reply.stat().st_size > 128 * 1024:
                        return {"error": "antigravity_reply_too_large"}
                    try:
                        response = json.loads(reply.read_text())
                    except ValueError:
                        return {"error": "antigravity_invalid_envelope"}
                    if not isinstance(response, dict) or response.get("request_id") != key:
                        return {"error": "antigravity_request_mismatch"}
                    call = response.get("call")
                    if not isinstance(call, dict):
                        return {"error": "antigravity_invalid_envelope"}
                    return {"text": json.dumps(call), "model_id": self.model}
                time.sleep(1)
            return {"error": "antigravity_timeout"}
        finally:
            active.unlink(missing_ok=True)
