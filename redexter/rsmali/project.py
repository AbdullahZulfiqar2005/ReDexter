"""A single-file workspace. Mappings are checked, never trusted as patch input."""
from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path
from tempfile import NamedTemporaryFile, TemporaryDirectory

from .edits import compile_view
from .model import Document, Invalid, digest
from .parser import parse
from .view import mapping, render


def _json(data):
    return (json.dumps(data, sort_keys=True, indent=2) + "\n").encode()


def _manifest(name, doc):
    return _json({"schema": 1, "engine": "rsmali", "name": name,
                  "dex": None, "sha256": digest(doc.source)})


def _write_tree(out: Path, files: dict[str, bytes]):
    if out.exists() or out.is_symlink():
        raise Invalid(f"destination already exists {out}")
    out.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=out.parent) as tmp:
        for name, data in files.items():
            dest = Path(tmp) / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(data)
            if dest.read_bytes() != data:
                raise Invalid(f"write verification failed {name}")
        Path(tmp).rename(out)


def _file(root, name):
    path = root
    for piece in Path(name).parts:
        path = path / piece
        if path.is_symlink():
            raise Invalid(f"unexpected symlink {path}")
    if not path.is_file():
        raise Invalid(f"missing file {path}")
    return path


def _validate_name(name):
    if (not isinstance(name, str) or Path(name).name != name
            or Path(name).suffix != ".smali" or "\\" in name
            or not name.isprintable()):
        raise Invalid("expected a single .smali filename")


def create(source: Path, out: Path):
    if source.is_symlink() or not source.is_file():
        raise Invalid("expected ordinary file")
    name = source.name
    _validate_name(name)
    doc = parse(source.read_bytes())
    _write_tree(out, {"project.json": _manifest(name, doc), "original/" + name: doc.source,
                      "view/" + source.stem + ".rsm": render(doc),
                      "maps/source.json": _json(mapping(doc))})
    return out / "view" / (source.stem + ".rsm")


@dataclass(frozen=True)
class Project:
    doc: Document
    name: str
    view: Path

    @classmethod
    def load(cls, root: Path):
        if root.is_symlink():
            raise Invalid("unexpected project symlink")
        data = _file(root, "project.json").read_bytes()
        info = json.loads(data)
        name = info.get("name") if isinstance(info, dict) else None
        _validate_name(name)
        doc = parse(_file(root, "original/" + name).read_bytes())
        if data != _manifest(name, doc):
            raise Invalid("stale source or incompatible manifest")
        if _file(root, "maps/source.json").read_bytes() != _json(mapping(doc)):
            raise Invalid("stale source map")
        return cls(doc, name, _file(root, "view/" + Path(name).stem + ".rsm"))

    def compile(self):
        return compile_view(self.doc, self.view.read_bytes())

    def export(self, out: Path):
        result, patches = self.compile()
        _write_tree(out, {self.name: result})
        return patches

    def undo(self, backup_dir=None):
        previous = self.view.read_bytes()
        baseline = render(self.doc)
        if previous == baseline:
            return None
        with NamedTemporaryFile(dir=backup_dir or self.view.parent, prefix="undo-", delete=False) as backup:
            backup.write(previous)
        with TemporaryDirectory(dir=self.view.parent) as tmp:
            new = Path(tmp) / self.view.name
            new.write_bytes(baseline)
            new.replace(self.view)
        return Path(backup.name)
