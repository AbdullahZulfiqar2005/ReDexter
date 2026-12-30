"""Partition-aware directory snapshots. Only disk-discovered paths are opened."""
from __future__ import annotations

from contextlib import contextmanager
import re
from pathlib import Path
from tempfile import TemporaryDirectory

from .model import Invalid, digest
from .parser import parse
from .project import Project, _file, _json
from .view import mapping, render

PARTITION = re.compile(r"smali(?:_classes(?:[2-9]|[1-9][0-9]+))?")


def inventory(root: Path):
    if root.is_symlink() or not root.is_dir():
        raise Invalid(f"expected ordinary directory {root}")
    folders, names = [], []
    stack = [root]
    while stack:
        for path in stack.pop().iterdir():
            name = path.relative_to(root).as_posix()
            if path.is_symlink() or not name.isprintable() or "\\" in name:
                raise Invalid(f"unsafe entry {name!r}")
            if path.is_dir():
                if path.name == ".git":
                    raise Invalid("select a source directory outside Git metadata")
                folders.append(name)
                stack.append(path)
            elif path.is_file():
                names.append(name)
            else:
                raise Invalid(f"unsupported file {name}")
    return sorted(folders), sorted(names)


@contextmanager
def staging(source, out):
    if out.resolve().is_relative_to(source.resolve()):
        raise Invalid("destination must be outside input directory")
    if out.exists() or out.is_symlink():
        raise Invalid(f"destination already exists {out}")
    out.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=out.parent) as temp:
        yield Path(temp)
        if out.exists() or out.is_symlink():
            raise Invalid(f"destination appeared during export {out}")
        Path(temp).rename(out)


def _save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as stream:
        stream.write(data)
    if path.read_bytes() != data:
        raise Invalid(f"write verification failed {path}")


def _describe(source, dest=None):
    folders, names = inventory(source)
    partitions = {f for f in folders if PARTITION.fullmatch(f)}
    files = {}
    identities = set()
    if dest:
        for folder in folders:
            (dest / "original" / folder).mkdir(parents=True, exist_ok=True)
    for name in names:
        raw = (source / name).read_bytes()
        entry = files[name] = {"sha256": digest(raw)}
        if dest:
            _save(dest / "original" / name, raw)
        top = name.split("/")[0]
        if Path(name).suffix != ".smali" or (partitions and top not in partitions):
            continue
        partition = top if partitions else "."
        try:
            doc = parse(raw)
        except Invalid as exc:
            raise Invalid(f"{name} {exc}") from exc
        key = (partition, doc.owner)
        if key in identities:
            raise Invalid(f"{name} duplicate owner {doc.owner} in {partition}")
        identities.add(key)
        view = Path(name).with_suffix(".rsm").as_posix()
        entry.update(partition=partition, owner=doc.owner, view=view,
                     methods=len(doc.methods), readable=sum(not m.reason for m in doc.methods))
        if dest:
            _save(dest / "view" / view, render(doc))
            _save(dest / "maps" / (name + ".json"), _json(mapping(doc)))
    if not identities:
        raise Invalid("no Smali classes found")
    return {"engine": "rsmali-tree", "schema": 2, "folders": folders, "files": files}


def create_tree(source, out):
    with staging(source, out) as temp:
        info = _describe(source, temp)
        _save(temp / "project.json", _json(info))
    return out / "view"


class Tree:
    def __init__(self, root):
        if root.is_symlink():
            raise Invalid("unexpected project symlink")
        self.root = root
        original = root / "original"
        self.info = _describe(original)
        if _file(root, "project.json").read_bytes() != _json(self.info):
            raise Invalid("stale source tree or incompatible manifest")
        self.files = self.info["files"]
        self.classes = {n: f for n, f in self.files.items() if "view" in f}
        expected = {f["view"] for f in self.classes.values()}
        actual = set(inventory(root / "view")[1])
        if actual != expected:
            raise Invalid(f"unexpected or missing view {min(actual ^ expected)}")
        if set(inventory(root / "maps")[1]) != {n + ".json" for n in self.classes}:
            raise Invalid("unexpected or missing source map")

    def original(self, name):
        data = _file(self.root / "original", name).read_bytes()
        if digest(data) != self.files[name]["sha256"]:
            raise Invalid(f"source changed during operation {name}")
        return data

    def select(self, name):
        if name not in self.classes:
            raise Invalid("select a source with --file and its relative .smali path")
        doc = parse(self.original(name))
        if _file(self.root / "maps", name + ".json").read_bytes() != _json(mapping(doc)):
            raise Invalid(f"stale source map {name}")
        return Project(doc, name, _file(self.root / "view", self.classes[name]["view"]))

    def compiled(self):
        for name in self.classes:
            project = self.select(name)
            try:
                result, patches = project.compile()
            except Invalid as exc:
                raise Invalid(f"{name} {exc}") from exc
            yield project, result, patches

    def write(self, out):
        count = 0
        with staging(self.root, out) as temp:
            for folder in self.info["folders"]:
                (temp / folder).mkdir(parents=True, exist_ok=True)
            for name in self.files.keys() - self.classes.keys():
                _save(temp / name, self.original(name))
            for project, result, patches in self.compiled():
                count += len(patches)
                _save(temp / project.name, result)
        return count

    def verify(self, out):
        if inventory(out) != (self.info["folders"], list(self.files)):
            raise Invalid("export directory inventory differs")
        for name in self.files.keys() - self.classes.keys():
            if (out / name).read_bytes() != self.original(name):
                raise Invalid(f"unexpected resource change {name}")
        for project, result, _ in self.compiled():
            if (out / project.name).read_bytes() != result:
                raise Invalid(f"export differs {project.name}")
