"""Dynamic Maven Central / Google Maven library resolver for unpruned third-party packages."""

from __future__ import annotations

import json
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class MavenCandidate:
    package_prefix: str   # e.g., "org/commonmark"
    sample_fqn: str       # e.g., "org.commonmark.parser.Parser"
    group_id: str
    artifact_id: str
    version: str

    @property
    def coordinate(self) -> str:
        return f"{self.group_id}:{self.artifact_id}:{self.version}"


# Skip Android framework, JDK, or already-handled prefixes
_SKIP_PREFIXES = (
    "android/",
    "androidx/",
    "java/",
    "javax/",
    "kotlin/",
    "kotlinx/",
    "dalvik/",
    "org/json/",
    "org/w3c/",
    "org/xml/",
    "j$/",
)


def discover_unpruned_third_party_packages(
    java_root: Path,
    app_package: str,
    min_files: int = 3,
) -> list[tuple[str, str]]:
    """Find non-app top-level 2-segment packages with >= min_files Java files.

    Returns list of (package_prefix, representative_class_fqn).
    """
    if not java_root.is_dir():
        return []
    app_prefix = app_package.replace(".", "/").strip("/")
    app_root_2 = "/".join(app_prefix.split("/")[:2]) if app_prefix else ""

    buckets: dict[str, list[Path]] = {}
    for jf in sorted(java_root.rglob("*.java")):
        rel = jf.relative_to(java_root).as_posix()
        if any(rel.startswith(sp) for sp in _SKIP_PREFIXES):
            continue
        parts = rel.split("/")
        if len(parts) < 3:
            continue
        # Skip R8 single-letter / pNNN obfuscated packages
        if len(parts[0]) <= 2 or (parts[0].startswith("p") and parts[0][1:4].isdigit()):
            continue
        pkg2 = f"{parts[0]}/{parts[1]}"
        # Never touch the app's own org/domain prefix
        if app_prefix and (
            pkg2 == app_root_2
            or app_prefix.startswith(pkg2 + "/")
            or pkg2.startswith(app_prefix + "/")
        ):
            continue
        # For com/github/<user>/<repo> or org/<org>/<lib>, use 3 segments if parts[1] == "github"
        pkg_key = f"{parts[0]}/{parts[1]}/{parts[2]}" if parts[1] in ("github", "google", "apache") and len(parts) >= 4 else pkg2
        buckets.setdefault(pkg_key, []).append(jf)

    results: list[tuple[str, str]] = []
    for pkg_key, files in sorted(buckets.items()):
        if len(files) < min_files:
            continue
        # Pick a clean non-R/BuildConfig/internal class as the Maven Central fingerprint
        chosen = None
        for f in files:
            if f.stem not in ("R", "BuildConfig") and "$" not in f.stem and "internal" not in f.as_posix():
                chosen = f
                break
        if chosen is None:
            chosen = files[0]
        fqn = chosen.relative_to(java_root).with_suffix("").as_posix().replace("/", ".")
        results.append((pkg_key, fqn))
    return results


def query_maven_central_by_fqn(fqn: str, cache_path: Path | None = None) -> tuple[str, str, str] | None:
    """Query official Maven Central Solr API for a fully-qualified Java class name (`fc:<fqn>`)."""
    cache: dict[str, list[str] | None] = {}
    if cache_path and cache_path.is_file():
        try:
            cache = json.loads(cache_path.read_text(encoding="utf-8"))
        except Exception:
            cache = {}
    if fqn in cache:
        val = cache[fqn]
        return (val[0], val[1], val[2]) if val else None

    url = "https://search.maven.org/solrsearch/select?q=" + urllib.parse.quote(f'fc:"{fqn}"') + "&rows=5&wt=json"
    result: tuple[str, str, str] | None = None
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "ReDexter/0.2"})
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        docs = data.get("response", {}).get("docs", [])
        if docs:
            # Prefer non-uber/non-shaded standard artifacts
            doc = docs[0]
            g, a, v = doc.get("g", ""), doc.get("a", ""), doc.get("v", "")
            if g and a and v:
                result = (g, a, v)
    except Exception:
        result = None

    if cache_path is not None:
        cache[fqn] = list(result) if result else None
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        cache_path.write_text(json.dumps(cache, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return result


# Well-known JitPack / non-Central Android libraries (resolved when Maven Central has no match)
_JITPACK_FALLBACKS: dict[str, tuple[str, str, str]] = {
    "com/github/mikephil/charting": ("com.github.PhilJay", "MPAndroidChart", "v3.1.0"),
}


def resolve_unpruned_libraries(
    java_root: Path,
    app_package: str,
    cache_path: Path | None = None,
) -> list[MavenCandidate]:
    """Discover non-app Java package trees and resolve their Maven Central / JitPack coordinates."""
    candidates: list[MavenCandidate] = []
    seen_coords: set[str] = set()
    for pkg_prefix, fqn in discover_unpruned_third_party_packages(java_root, app_package):
        hit = None
        for jp_prefix, jp_coord in _JITPACK_FALLBACKS.items():
            if pkg_prefix == jp_prefix or fqn.replace(".", "/").startswith(jp_prefix + "/"):
                hit = jp_coord
                pkg_prefix = jp_prefix
                break
        if hit is None:
            hit = query_maven_central_by_fqn(fqn, cache_path=cache_path)
        if hit is None:
            continue
        g, a, v = hit
        coord = f"{g}:{a}:{v}"
        if coord in seen_coords:
            continue
        seen_coords.add(coord)
        candidates.append(
            MavenCandidate(
                package_prefix=pkg_prefix,
                sample_fqn=fqn,
                group_id=g,
                artifact_id=a,
                version=v,
            )
        )
    return candidates
