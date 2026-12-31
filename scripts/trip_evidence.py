"""Check the small Field Trip CI download using only Python and the owned sources."""
from pathlib import Path
from tempfile import TemporaryDirectory
import xml.etree.ElementTree as ET
from zipfile import ZipFile

from redexter.rsmali.model import digest, Invalid
from redexter.rsmali.audit import audit
from scripts.field_trip import prepare

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures/FieldTrip"


def require(ok, label):
    if not ok:
        raise Invalid(f"hosted evidence mismatch in {label}")


def check(root):
    checksums = {name: h for h, name in (line.split() for line in
                 (root / "checksums.txt").read_text().splitlines())}
    outputs = {}
    for arm in ("original", "control", "edited"):
        apk = root / (arm + ".apk")
        checksum = digest(apk.read_bytes())
        require(checksums.get("evidence/" + apk.name) == checksum, arm + " APK")
        with ZipFile(apk) as z:
            dex = digest(z.read("classes.dex"))
            require(z.read("assets/note.txt") == (FIXTURE / "assets/note.txt").read_bytes(), "asset")
        require([v for k, v in checksums.items() if k.endswith(f"/{arm}/classes.dex")] == [dex], "DEX")
        signature = (root / (arm + ".signature.txt")).read_text()
        require(signature.startswith("Verifies\n"), "hosted signature report")
        xml = ET.parse(root / (arm + ".xml"))
        text = [n.get("text") for n in xml.iter("node") if n.get("package") == "demo.fieldtrip"
                and n.get("class") == "android.widget.TextView" and n.get("text")]
        expected = "Ridge #2: 15" if arm == "edited" else "Trail #1: 7"
        require(expected in text, arm + " Android UI")
        outputs[arm] = dict(apk_sha256=checksum, dex_sha256=dex, text=expected,
                            screenshot_sha256=digest((root / (arm + ".png")).read_bytes()))
    require(outputs["control"]["dex_sha256"] == outputs["original"]["dex_sha256"]
            != outputs["edited"]["dex_sha256"], "control identity")
    with TemporaryDirectory() as tmp:
        temp = Path(tmp)
        source = temp / "input"
        for arm in ("control", "edited"):
            for name in ("Main", "Trip"):
                data = (root / arm / "demo" / (name + ".smali")).read_bytes()
                relative = Path("smali/demo") / (name + ".smali")
                if arm == "control":
                    (source / relative).parent.mkdir(parents=True, exist_ok=True)
                    (source / relative).write_bytes(data)
                else:
                    require(data == (temp / "trial/edited" / relative).read_bytes(), str(relative))
            if arm == "control":
                prepare(source, temp / "trial")
        for name in ("plan.json", "evidence.json", "changes.diff"):
            require((temp / "trial" / name).read_bytes() == (root / name).read_bytes(), name)
        verification = audit(temp / "trial", source, temp / "trial.json")
    return {"variants": outputs, "text_replay": verification}
