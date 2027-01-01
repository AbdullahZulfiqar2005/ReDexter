"""Bounded, deterministic ZIP transport for source trees. No APK extraction."""
from pathlib import Path
import shutil
import stat
from tempfile import TemporaryDirectory
from zipfile import BadZipFile, ZipFile, ZipInfo, ZIP_STORED, ZIP_DEFLATED

from .model import Invalid
from .tree import inventory, staging

MAX_FILES = 10000
MAX_SIZE = 64 * 1024 * 1024


def pack(root, out):
    if out.suffix != ".zip" or out.resolve().is_relative_to(root.resolve()):
        raise Invalid("use an external .zip destination")
    folders, names = inventory(root)
    if len(folders) + len(names) > MAX_FILES:
        raise Invalid("too many archive entries")
    if out.is_symlink() or out.exists():
        raise Invalid("destination exists")
    out.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=out.parent) as tmp:
        archive = Path(tmp) / "source.zip"
        total = 0
        with ZipFile(archive, "x") as z:
            for folder in folders:
                z.writestr(ZipInfo(folder + "/"), b"")
            for name in names:
                path = root / name
                total += path.stat().st_size
                if total > MAX_SIZE:
                    raise Invalid("archive input too large")
                z.writestr(ZipInfo(name), path.read_bytes(), compress_type=ZIP_DEFLATED)
        out.hardlink_to(archive)


def unpack(archive, out, *, max_size=None, max_files=None):
    max_size = MAX_SIZE if max_size is None else max_size
    max_files = MAX_FILES if max_files is None else max_files
    if (archive.suffix != ".zip" or archive.is_symlink() or not archive.is_file()
            or archive.stat().st_size > max_size + 4 * 1024 * 1024):
        raise Invalid("expected ordinary source ZIP within size limit")
    try:
        with ZipFile(archive) as z, staging(archive, out) as root:
            seen = set()
            if len(z.infolist()) > max_files:
                raise Invalid("too many archive entries")
            total = 0
            for item in z.infolist():
                name = item.filename.removesuffix("/")
                kind = stat.S_IFMT(item.external_attr >> 16)
                if (not name.isprintable() or "\\" in name or ":" in name
                        or any(p in ("", ".", "..", ".git") for p in name.split("/"))
                        or item.orig_filename != item.filename or name in seen
                        or kind not in (0, stat.S_IFDIR if item.is_dir() else stat.S_IFREG)
                        or item.flag_bits & 1 or item.compress_type not in (ZIP_STORED, ZIP_DEFLATED)):
                    raise Invalid(f"unsupported ZIP entry {name!r}")
                seen.add(name)
                total += item.file_size
                if total > max_size:
                    raise Invalid("expanded archive too large")
                path = root / name
                if item.is_dir():
                    if item.file_size:
                        raise Invalid("directory entry has content")
                    path.mkdir(exist_ok=True, parents=True)
                else:
                    path.parent.mkdir(parents=True, exist_ok=True)
                    with z.open(item) as src, path.open("xb") as f:
                        shutil.copyfileobj(src, f)
    except BadZipFile as exc:
        raise Invalid("invalid ZIP archive") from exc
