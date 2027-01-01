"""Validate enrolled inputs and index their compiled payload without extracting ZIP paths."""
from hashlib import sha256
import json
from pathlib import Path
import re
import zipfile


class Blocked(ValueError):
    pass


def digest(path):
    with path.open("rb") as f:
        return stream_hash(f)


def stream_hash(f):
    h = sha256()
    for data in iter(lambda: f.read(1024 * 1024), b""):
        h.update(data)
    return h.hexdigest()


def unique(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise ValueError(f"duplicate key {key}")
        obj[key] = value
    return obj


def manifest(path):
    spec = json.loads(path.read_bytes(), object_pairs_hook=unique)
    if not isinstance(spec, dict) or spec.get("schema") != 1 or not isinstance(spec.get("apps"), list):
        raise ValueError("expected schema 1 and apps list")
    seen = set()
    for app in spec["apps"]:
        if not isinstance(app, dict):
            raise ValueError("expected app object")
        for field in ("id", "apk", "sha256", "package", "version", "family", "source", "authorization"):
            if not isinstance(app.get(field), str) or not app[field].strip():
                raise ValueError(f"missing {field}")
        if (not re.fullmatch(r"[a-z][a-z0-9_-]{0,63}", app["id"]) or app["id"] in seen
                or not re.fullmatch(r"[A-Za-z0-9_-][A-Za-z0-9_.-]*\.apk", app["apk"])
                or not re.fullmatch(r"[0-9a-f]{64}", app["sha256"])
                or not re.fullmatch(r"[a-zA-Z]\w*(?:\.\w+)+", app["package"], re.ASCII)):
            raise ValueError("invalid or duplicate app identity")
        seen.add(app["id"])
        steps = app.get("steps", [])
        if not isinstance(steps, list) or len(steps) > 40:
            raise ValueError("invalid steps")
        for i, step in enumerate(steps):
            if not (step in ("launch", "restart") or
                    isinstance(step, dict) and set(step) == {"tap"} and
                    isinstance(step["tap"], str) and step["tap"]):
                raise ValueError("invalid UI step")
            if (i == 0) != (step == "launch"):
                raise ValueError("start once with launch")
        if steps and not re.fullmatch(r"\.?[A-Za-z_][\w.$]*", app.get("activity", ""), re.ASCII):
            raise ValueError("invalid activity")
        def check_screen(expected):
            if (not isinstance(expected, list) or len(expected) != len(steps)
                    or any(not isinstance(group, list) or not group or
                           not all(isinstance(s, str) and s for s in group) for group in expected)):
                raise ValueError("supply exact visible text for each step")
        check_screen(app.get("baseline", []))
        edits = app.get("edits", {})
        if not isinstance(edits, dict):
            raise ValueError("edits must be named requests")
        for key, edit in edits.items():
            if not isinstance(edit, dict):
                raise ValueError("expected edit object")
            if (not re.fullmatch(r"[a-z][a-z0-9_-]{0,63}", key)
                    or key in {"original", "package", "smali", "noop", "project", "decoded"}
                    or not isinstance(edit.get("method"), str) or "->" not in edit["method"]
                    or type(edit.get("from")) not in (int, str)
                    or type(edit["from"]) != type(edit.get("to")) or edit["from"] == edit["to"]
                    or not re.fullmatch(r"classes(?:[2-9]|[1-9][0-9]+)?\.dex", edit.get("dex", ""))):
                raise ValueError(f"invalid edit {key}")
            check_screen(edit.get("expected", []))
            if "negative_for" in edit:
                target = edits.get(edit["negative_for"])
                if not target or "negative_for" in target or target["expected"] == edit["expected"]:
                    raise ValueError("negative needs a distinct positive target")
            elif steps and edit["expected"] == app["baseline"]:
                raise ValueError("edit must have an observable effect")
    if not seen:
        raise ValueError("empty cohort")
    return spec


def partition(name):
    match = re.fullmatch(r"classes([2-9]|[1-9][0-9]+)?\.dex", name)
    if not match:
        raise Blocked("unexpected DEX name")
    return "smali_classes" + match[1] if match[1] else "smali"


def signature(name):
    return re.fullmatch(r"META-INF/(?:MANIFEST\.MF|[^/]+\.(?:SF|RSA|DSA|EC))", name, re.I)


def inspect_zip(apk):
    hashes, dex, seen = {}, {}, set()
    with zipfile.ZipFile(apk) as archive:
        entries = archive.infolist()
        if len(entries) > 50000 or sum(i.file_size for i in entries) > 1024**3:
            raise Blocked("APK exceeds pilot limits")
        for entry in entries:
            name = entry.filename
            if (name in seen or name.startswith("/") or "\\" in name
                    or ".." in name.split("/") or entry.flag_bits & 1):
                raise Blocked("ambiguous, unsafe or encrypted APK entry")
            seen.add(name)
            if entry.is_dir() or signature(name):
                continue
            with archive.open(entry) as f:
                h = stream_hash(f)
            if "/" not in name and name.endswith(".dex"):
                partition(name)
                dex[name] = h
            else:
                hashes[name] = h
    if "AndroidManifest.xml" not in hashes or "classes.dex" not in dex:
        raise Blocked("expected standalone APK with manifest and primary DEX")
    if set(dex) != {"classes.dex", *(f"classes{i}.dex" for i in range(2, len(dex)+1))}:
        raise Blocked("non-contiguous DEX partitions")
    return dex, hashes


def repack(apk, dex_paths, dest, *, compresslevel=None):
    with zipfile.ZipFile(apk) as source, zipfile.ZipFile(dest, "x") as out:
        for entry in source.infolist():
            name = entry.filename
            if entry.is_dir() or signature(name):
                continue
            data = dex_paths[name].read_bytes() if name in dex_paths else source.read(entry)
            out.writestr(entry, data, compresslevel=compresslevel)
