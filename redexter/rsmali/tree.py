"""Partition-aware directory snapshots. Only disk-discovered paths are opened."""
from __future__ import annotations

from collections import Counter
from contextlib import contextmanager
from multiprocessing import get_context
import re
from pathlib import Path
from tempfile import TemporaryDirectory

from .model import Invalid, digest
from .parser import parse
from .project import Project, _file, _json
from .view import mapping, rows
from .projection import metrics
from .timing import Stages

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


def _batch(args):
    source, dest, partitions, names, measure, count, remember = args
    clock = Stages() if measure else None
    stats = Counter() if count else None
    pins = {} if remember else None
    files = {}
    for name in names:
        if clock:
            clock.start("Read, hash and copy originals")
        raw = (source / name).read_bytes()
        entry = files[name] = {"sha256": digest(raw)}
        if dest:
            _save(dest / "original" / name, raw)
        top = name.split("/")[0]
        if Path(name).suffix != ".smali" or (partitions and top not in partitions):
            continue
        partition = top if partitions else "."
        if clock:
            clock.start("Parse Smali and identify methods")
        try:
            doc = parse(raw)
        except Invalid as exc:
            raise Invalid(f"{name} {exc}") from exc
        view = Path(name).with_suffix(".rsm").as_posix()
        entry.update(partition=partition, owner=doc.owner, view=view,
                     methods=len(doc.methods), readable=sum(not m.reason for m in doc.methods))
        if dest:
            if clock:
                clock.start("Render RSmali and count methods")
            displayed = list(rows(doc))
            if stats is not None:
                stats.update(metrics(doc, displayed))
            if clock:
                clock.start("Write and verify views")
            rendered = "".join(row.text + "\n" for row in displayed).encode()
            _save(dest / "view" / view, rendered)
            if clock:
                clock.start("Generate, write and verify maps")
            mapped = _json(mapping(doc, displayed))
            _save(dest / "maps" / (name + ".json"), mapped)
            if pins is not None:
                pins[name] = digest(rendered), digest(mapped)
    if clock:
        clock.start()
    return files, stats, pins, clock.durations if clock else {}


def _describe(source, dest=None, *, stats=None, profile=None, pins=None, workers=1):
    folders, names = inventory(source)
    partitions = {f for f in folders if PARTITION.fullmatch(f)}
    files = {}
    identities = set()
    if dest:
        for folder in folders:
            (dest / "original" / folder).mkdir(parents=True, exist_ok=True)

    def batches():
        for i in range(0, len(names), 32):
            yield (source, dest, partitions, names[i:i+32], profile is not None,
                   stats is not None, pins is not None)

    def collect(results):
        for entries, counts, hashes, times in results:
            for name, entry in entries.items():
                if "owner" in entry:
                    key = entry["partition"], entry["owner"]
                    if key in identities:
                        raise Invalid(f"{name} duplicate owner {entry['owner']} in {key[0]}")
                    identities.add(key)
                files[name] = entry
            if stats is not None:
                for key, n in counts.items():
                    stats[key] = stats.get(key, 0) + n
            if pins is not None:
                pins.update(hashes)
            for key, seconds in times.items():
                profile[key] = round(profile.get(key, 0) + seconds, 6)

    if workers > 1 and len(names) > 32:
        # Ordered collection preserves manifest order. Only the private APK worker opts in.
        with get_context("spawn").Pool(workers) as pool:
            collect(pool.imap(_batch, batches()))
    else:
        collect(map(_batch, batches()))
    if not identities:
        raise Invalid("no Smali classes found")
    return {"engine": "rsmali-tree", "schema": 2, "folders": folders, "files": files}


def create_tree(source, out, *, stats=None, profile=None):
    with staging(source, out) as temp:
        info = _describe(source, temp, stats=stats, profile=profile)
        _save(temp / "project.json", _json(info))
    return out / "view"


class Tree:
    def __init__(self, root):
        if root.is_symlink():
            raise Invalid("unexpected project symlink")
        self._open(root, _describe(root / "original"), None)

    @classmethod
    def generate(cls, source, root, *, stats, profile, workers=1, stage=None):
        """Only trust digests captured during this process's own verified writes."""
        pins = {}
        with staging(source, root) as temp:
            info = _describe(source, temp, stats=stats, profile=profile, pins=pins, workers=workers)
            _save(temp / "project.json", _json(info))
        if stage:
            stage("Validating project manifest")
        tree = cls.__new__(cls)
        tree._open(root, info, pins)
        return tree

    def _open(self, root, info, pins):
        self.root = root
        self.info = info
        self._pins = pins
        if pins is not None and inventory(root / "original") != (info["folders"], list(info["files"])):
            raise Invalid("unexpected source inventory")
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

    def save_view_index(self, apk_digest):
        if self._pins is None:
            raise Invalid("view index requires freshly generated files")
        views = {item["view"]: {"sha256": self._pins[name][0], "source": item["sha256"]}
                 for name, item in self.classes.items()}
        _save(self.root / "view-index.json", _json(dict(apk=apk_digest, manifest=digest(_json(self.info)), views=views)))

    def _unchanged(self, name):
        if self._pins is None:
            return False
        view_hash, map_hash = self._pins[name]
        if digest(_file(self.root / "maps", name + ".json").read_bytes()) != map_hash:
            raise Invalid(f"stale source map {name}")
        path = _file(self.root / "view", self.classes[name]["view"])
        return digest(path.read_bytes()) == view_hash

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
            for name in self.classes:
                if self._unchanged(name):
                    result = self.original(name)
                else:
                    try:
                        result, patches = self.select(name).compile()
                    except Invalid as exc:
                        raise Invalid(f"{name} {exc}") from exc
                    count += len(patches)
                _save(temp / name, result)
        return count

    def verify(self, out):
        if inventory(out) != (self.info["folders"], list(self.files)):
            raise Invalid("export directory inventory differs")
        for name in self.files.keys() - self.classes.keys():
            if (out / name).read_bytes() != self.original(name):
                raise Invalid(f"unexpected resource change {name}")
        for name in self.classes:
            result = self.original(name) if self._unchanged(name) else self.select(name).compile()[0]
            if (out / name).read_bytes() != result:
                raise Invalid(f"export differs {name}")
