from base64 import b64encode
from hashlib import sha256
import json
from pathlib import Path
import re

from redexter.rsmali.cli import main
from redexter.rsmali.experiment import run_experiment

ROOT = Path(__file__).resolve().parents[2]
FIX = ROOT / "fixtures/rsmali"
PLAN = ROOT / "examples/rsmali/counter.json"


def page_data(page):
    text = page.read_text()
    data, script = re.findall(r"<script[^>]*>(.*?)</script>", text, re.S)
    checksum = b64encode(sha256(script.encode()).digest()).decode()
    assert f"script-src 'sha256-{checksum}'" in text
    assert "default-src 'none'" in text
    assert "innerHTML" not in script and "fetch(" not in script
    return json.loads(data)


def test_roundtrip_plan(tmp_path):
    run = tmp_path / "paired"
    run_experiment(FIX, PLAN, run)
    page = tmp_path / "editor.html"
    command = ["editor", str(run / "project"), "--out", str(page)]
    assert main(command) == 0
    assert main(command) == 2
    files = page_data(page)
    assert [entry["file"] for entry in files] == ["Counter.smali", "Score.smali"]
    edits = []
    for file in files:
        for row in file["lines"]:
            after = "".join(p if isinstance(p, str) else p["value"] for p in row["parts"])
            if after != row["before"]:
                edits.append(dict(file=file["file"], source_sha256=file["source_sha256"],
                                  method=row["method"], line=row["line"],
                                  before=row["before"], after=after))
    assert edits == json.loads(PLAN.read_bytes())["edits"]
    replay = tmp_path / "replay.json"
    replay.write_text(json.dumps({"schema": 1, "edits": edits}))
    run_experiment(FIX, replay, tmp_path / "copy")
    assert (run / "evidence.json").read_bytes() == (tmp_path / "copy/evidence.json").read_bytes()


def test_unsafe_text_and_invalid_view(tmp_path):
    sample = tmp_path / "Input.smali"
    payload = b"</script><script>alert(1)</script>"
    sample.write_bytes((FIX / "Counter.smali").read_bytes().replace(b"Counter #1", payload).replace(b"const-string ", b"unknown-string "))
    work = tmp_path / "work"
    page = tmp_path / "offline.html"
    assert main(["open", str(sample), "--out", str(work)]) == 0
    assert main(["editor", str(work), "--out", str(page)]) == 0
    assert payload not in page.read_bytes()
    files = page_data(page)
    assert any(payload.decode() in row["source"] for row in files[0]["lines"])
    raw = [row for row in files[0]["lines"] if "title()" in row["method"]]
    assert raw and all(isinstance(p, str) for row in raw for p in row["parts"])
    view = work / "view/Input.rsm"
    view.write_text("invalid")
    dest = tmp_path / "broken.html"
    assert main(["editor", str(work), "--out", str(dest)]) == 2
    assert not dest.exists()
