from pathlib import Path
import json
import stat
from zipfile import ZipFile, ZipInfo

import pytest

from redexter.rsmali.archives import pack, unpack
from redexter.rsmali.audit import audit
from redexter.rsmali.edits import compile_view
from redexter.rsmali.model import Invalid
from redexter.rsmali.parser import parse
from redexter.rsmali.view import render
from scripts.field_trip import prepare

SOURCE = Path(__file__).resolve().parents[2] / "fixtures/FieldTrip"
TRIP = (SOURCE / "smali/demo/Trip.smali").read_bytes()


def method(body, result="Ljava/lang/String;", params=""):
    return parse(f""".class Ldemo/X;
.method static f({params}){result}
.locals 2
{body}
.end method
""".encode())


def test_strings():
    doc = method('const-string v0, "سلام # \\"quote\\"" # untouched\nreturn-object v0')
    doc = parse(doc.source.replace(b"\n", b"\r\n"))
    view = render(doc)
    assert b"return result" in view and b"raw smali" not in view
    assert compile_view(doc, view)[0] == doc.source
    for value in ['""', r'"hello\n\t#"', '"雪"', r'"\u03b1"', '"✨"']:
        old = '"سلام # \\"quote\\""'.encode()
        result, patches = compile_view(doc, view.replace(old, value.encode()))
        assert len(patches) == 1 and result == doc.source.replace(old, value.encode())
    for bad in [r'"\x20"', r'"\uD800"', r'"\u0000"', '"x" # y', '"unbalanced']:
        with pytest.raises(Invalid):
            compile_view(doc, view.replace(old, bad.encode()))


def test_calls_objects_and_switch():
    doc = parse(TRIP)
    view = render(doc)
    assert all(not m.reason for m in doc.methods)
    assert b"public constructor() {\n    super()" in view
    assert b"result.points = temp1" in view and b"this.points" in view
    assert b"switch count { 6 -> six, 10 -> ten" in view
    assert compile_view(doc, view)[0] == TRIP
    for before, after in [(b"temp1 = 3", b"temp1 = -8"), (b"temp1 = 3", b"temp1 = 7")]:
        out, _ = compile_view(doc, view.replace(before, after))
        assert out == TRIP.replace(b"0x3", hex(int(after.split()[-1])).encode())
    for before, after in [(b"temp1 = 3", b"temp1 = 8"), (b"this.points", b"this.other"),
                          (b"result.init()", b"result.read()"), (b"10 -> ten", b"9 -> ten"),
                          (b"callResult", b"temp1"), (b"Trip.sum", b"Trip.bonus")]:
        with pytest.raises(Invalid):
            compile_view(doc, view.replace(before, after))


@pytest.mark.parametrize("old,new", [
    (b"invoke-direct {v0}", b"invoke-direct {v1}"),
    (b"invoke-virtual {v0}", b"invoke-virtual {v1}"),
    (b"move-result v1", b"move-result-object v1"),
    (b"move-result v1", b"const/4 v1, 0x2\n    move-result v1"),
    (b"iput v1", b"iput-object v1"),
    (b"sum(I)I", b"sum(II)I"),
    (b"0xa -> :ten", b"0x5 -> :ten"),
    (b"0xa -> :ten", b"0xa -> :missing"),
    (b'"Trail #1: "', rb'"\q"'),
])
def test_fallback(old, new):
    doc = parse(TRIP.replace(old, new, 1))
    assert not doc.methods[0].reason
    assert sum(bool(m.reason) for m in doc.methods[1:]) == 1
    assert compile_view(doc, render(doc))[0] == doc.source


def test_packed():
    body = """packed-switch p0, :tab
return p0
:a
const/4 v0, 1
return v0
:b
const/4 v0, 2
return v0
:tab
.packed-switch -0x1
    :a
    :b
.end packed-switch"""
    doc = method(body, "I", "I")
    assert b"-1 -> a, 0 -> b" in render(doc)
    edited, _ = compile_view(doc, render(doc).replace(b"result = 2", b"result = 3"))
    assert edited == doc.source.replace(b"v0, 2", b"v0, 3")
    assert method(body.replace("return p0", "return v0"), "I", "I").methods[0].reason


def test_object_moves_and_interface():
    doc = method("""move-object v0, p0
invoke-interface {v0}, Ldemo/Name;->label()Ljava/lang/String;
move-result-object v1
iput-object v1, v0, Ldemo/Name;->saved:Ljava/lang/String;
iget-object v1, v0, Ldemo/Name;->saved:Ljava/lang/String;
return-object v1""", params="Ldemo/Name;")
    assert b"result.label()" in render(doc)
    assert compile_view(doc, render(doc))[0] == doc.source
    assert not method("return-void", "V").methods[0].reason


def test_evidence(tmp_path):
    dest = tmp_path / "trial"
    prepare(SOURCE, dest)
    assert audit(dest, SOURCE, dest.with_suffix(".json"))["token_edits"] == 3


@pytest.mark.parametrize("name", ["changes.diff", "evidence.json", "plan.json",
                                  "edited/assets/note.txt", "control/smali/demo/Trip.smali",
                                  "preview/smali/demo/Trip.smali.html", "project/project.json",
                                  "edited/smali/demo/Trip.smali", "extra"])
def test_bundle_tamper(tmp_path, name):
    dest = tmp_path / "trial"
    prepare(SOURCE, dest)
    (dest / name).write_bytes(b"broken")
    with pytest.raises(ValueError):
        audit(dest, SOURCE, dest.with_suffix(".json"))


def test_fake_change_record(tmp_path):
    dest = tmp_path / "trial"
    prepare(SOURCE, dest)
    report = dest / "evidence.json"
    data = json.loads(report.read_bytes())
    data["changes"][0]["start"] += 1
    report.write_text(json.dumps(data))
    with pytest.raises(Invalid, match="patch record"):
        audit(dest, SOURCE, dest.with_suffix(".json"))


def test_zip(tmp_path):
    dest = tmp_path / "one.zip"
    pack(SOURCE, dest)
    unpack(dest, tmp_path / "tree")
    pack(tmp_path / "tree", tmp_path / "two.zip")
    assert dest.read_bytes() == (tmp_path / "two.zip").read_bytes()
    assert (tmp_path / "tree/smali/demo/Trip.smali").read_bytes() == TRIP
    with pytest.raises(Invalid):
        pack(SOURCE, dest)


@pytest.mark.parametrize("name", ["../escape", "/absolute", r"..\bad", "C:/bad", "folder/./bad", "link"])
def test_unsafe_zip(tmp_path, name):
    archive = tmp_path / "test.zip"
    with ZipFile(archive, "x") as z:
        item = ZipInfo(name)
        if name == "link":
            item.external_attr = stat.S_IFLNK << 16
        z.writestr(item, b"x")
    with pytest.raises(Invalid):
        unpack(archive, tmp_path / "out")
    assert list(tmp_path.iterdir()) == [archive]


def test_file_path_view():
    data = (SOURCE.parent / "FileLabel/Label.smali").read_bytes()
    doc = parse(data)
    view = render(doc)
    assert b"allocate java.io.File" in view and b"result.getName()" in view
    assert compile_view(doc, view) == (data, [])
    out, _ = compile_view(doc, view.replace(b"note.txt", b"map.txt"))
    assert out == data.replace(b"note.txt", b"map.txt")
    with pytest.raises(Invalid):
        compile_view(doc, view.replace(b"getName()", b"other()"))


def test_unsupported_reference_control_flow():
    doc = method('const-string v0, "text"\nif-eqz p0, :end\n:end\nreturn-object v0', params="I")
    assert doc.methods[0].reason
    assert compile_view(doc, render(doc)) == (doc.source, [])


def test_damaged_bundle_inventory(tmp_path):
    dest = tmp_path / "trial"
    prepare(SOURCE, dest)
    (dest / "control/assets/note.txt").unlink()
    with pytest.raises(Invalid, match="control"):
        audit(dest, SOURCE, dest.with_suffix(".json"))


def test_file_boundaries(tmp_path, monkeypatch):
    from redexter.rsmali import archives
    source = tmp_path / "files"
    (source / "empty").mkdir(parents=True)
    (source / "note").write_bytes(b"1234")
    archive = tmp_path / "source.zip"
    monkeypatch.setattr(archives, "MAX_SIZE", 4)
    pack(source, archive)
    unpack(archive, tmp_path / "restored")
    assert (tmp_path / "restored/empty").is_dir()
    monkeypatch.setattr(archives, "MAX_SIZE", 3)
    with pytest.raises(Invalid, match="large"):
        unpack(archive, tmp_path / "failed")
    with pytest.raises(Invalid, match="large"):
        pack(source, tmp_path / "failed.zip")
    assert not (tmp_path / "failed").exists() and not (tmp_path / "failed.zip").exists()


def test_duplicate_zip_entry(tmp_path):
    path = tmp_path / "test.zip"
    with ZipFile(path, "x") as z:
        z.writestr("file", b"good")
        with pytest.warns(UserWarning):
            z.writestr("file", b"wrong")
    with pytest.raises(Invalid):
        unpack(path, tmp_path / "out")


def test_editor_string_field(tmp_path):
    from redexter.rsmali.editor import editor
    from redexter.rsmali.tree import Tree, create_tree
    path = tmp_path / "tree"
    create_tree(SOURCE, path)
    page = editor([Tree(path).select("smali/demo/Trip.smali")])
    content = page.split('id="data">')[1].split('</script>')[0]
    lines = json.loads(content)[0]["lines"]
    fields = [part for row in lines for part in row["parts"]
              if isinstance(part, dict) and not part["bits"] and not part["choices"]]
    assert len(fields) == 1 and fields[0]["value"] == '"Trail #1: "'
