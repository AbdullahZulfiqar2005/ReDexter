"""File exchange fallback for Colab sessions without MCP. Rerun for each round."""
from pathlib import Path
from google.colab import files

uploaded = files.upload()
output = Path("/content/responses.jsonl")
output.touch()
done = {json.loads(row)["request_id"] for row in output.read_text().splitlines() if row}
with output.open("a") as stream:
    for data in uploaded.values():
        for row in data.decode().splitlines():
            if not row.strip():
                continue
            req = json.loads(row)
            if req["request_id"] in done:
                continue
            reply = infer(req)
            stream.write(json.dumps(reply) + "\n")
            stream.flush()
            done.add(req["request_id"])
            print(req["request_id"], reply["latency_seconds"])
Path("/content/runtime_metadata.json").write_text(json.dumps(metadata, indent=2))
files.download(str(output))
files.download("/content/runtime_metadata.json")
