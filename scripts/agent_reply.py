"""Colab side of the Antigravity exchange. Never executes response content."""
import argparse
import json
from pathlib import Path
import re
import sys
import tempfile
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from redexter.repair.tool_schema import edit_error


def reply(directory, request_id, call):
    if not re.fullmatch(r"[0-9a-f]{32}", request_id):
        raise ValueError("Invalid request ID")
    error = edit_error(call)
    if error:
        raise ValueError(error + " Correct the call and resubmit the same request ID.")
    pending = json.loads((directory / "pending.json").read_text())
    if pending["request_id"] != request_id:
        raise ValueError("This request is no longer current")
    final = directory / f"{request_id}.json"
    with tempfile.NamedTemporaryFile("w", dir=directory, delete=False) as temp:
        json.dump({"request_id": request_id, "call": call}, temp)
    try:
        final.hardlink_to(Path(temp.name))
    finally:
        Path(temp.name).unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=Path("/content/redexter-results-v4"))
    parser.add_argument("--reply", help="Current request ID. Read one JSON tool call from stdin.")
    parser.add_argument("--wait", type=int, default=30)
    args = parser.parse_args()
    directory = args.out / "antigravity"
    if args.reply:
        reply(directory, args.reply, json.load(sys.stdin))
    deadline = time.monotonic() + args.wait
    while True:
        try:
            request = json.loads((directory / "pending.json").read_text())
            if not (directory / (request["request_id"] + ".json")).exists():
                print(json.dumps(request, indent=2))
                return
        except FileNotFoundError:
            pass
        if (args.out / "summary.json").is_file():
            report = json.loads((args.out / "summary.json").read_text())
            if report.get("paused"):
                print("Batch paused. Reconnect and relaunch with --resume.")
                return
            rows = report["apps"]
            if all(r["status"] != "pending" for r in rows):
                print("Batch finished")
                return
        if time.monotonic() >= deadline:
            print("No pending request yet. Check the batch log and poll again.")
            return
        time.sleep(1)


if __name__ == "__main__":
    main()
