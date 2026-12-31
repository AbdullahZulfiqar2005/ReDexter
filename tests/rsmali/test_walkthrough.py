from base64 import b64decode
from hashlib import sha256
from html.parser import HTMLParser
import json
from pathlib import Path

from scripts.trip_walkthrough import panel, SECTIONS


class Report(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids = set()
        self.links = set()
        self.images = []

    def handle_starttag(self, tag, attrs):
        fields = dict(attrs)
        assert tag not in {"script", "iframe", "object"}
        if "id" in fields:
            assert fields["id"] not in self.ids
            self.ids.add(fields["id"])
        if tag == "a" and fields["href"].startswith("#"):
            self.links.add(fields["href"][1:])
        if tag == "img":
            data = fields["src"]
            assert data.startswith("data:image/png;base64,")
            self.images.append(sha256(b64decode(data.split(",")[1], validate=True)).hexdigest())


def test_saved_report():
    root = Path(__file__).resolve().parents[2] / "docs/rsmali"
    page = (root / "field-trip.html").read_text()
    evidence = json.loads((root / "field-trip.json").read_bytes())
    reader = Report()
    reader.feed(page)
    reader.close()
    assert reader.links <= reader.ids
    assert len([k for k in reader.ids if k.startswith("step")]) == len(SECTIONS) + 1
    assert reader.images == [v["screenshot_sha256"] for v in evidence["variants"].values()]
    assert str(evidence["run"]) in page
    assert "{{" not in page and "Trip.sum(temp1)" in page
    assert page.count('class="panels"') == 7
    assert page.count("Rebuilt Smali") == 7


def test_highlight_escaping():
    html = panel("Example", ["<script>", "same"], ["changed", "same"], "before")
    assert "<script>" not in html
    assert 'class="changed">&lt;script&gt;' in html
    assert 'class="">same' in html
