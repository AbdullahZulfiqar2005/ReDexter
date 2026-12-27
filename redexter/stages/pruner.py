"""Stage 1: Third-party library fingerprinting (META-INF/*.version) and safe pruning."""

from __future__ import annotations

import re
import shutil
import zipfile
from dataclasses import dataclass, field
from pathlib import Path


# Mapping from META-INF/<artifact>.version filenames (or prefixes) to Maven group:artifact
# and the decompiled Java package prefixes that belong to them.
KNOWN_LIBRARIES: dict[str, tuple[str, list[str]]] = {
    "androidx.appcompat_appcompat": (
        "androidx.appcompat:appcompat",
        ["androidx/appcompat"],
    ),
    "androidx.appcompat_appcompat-resources": (
        "androidx.appcompat:appcompat-resources",
        ["androidx/appcompat"],
    ),
    "androidx.core_core": (
        "androidx.core:core",
        ["androidx/core"],
    ),
    "androidx.activity_activity": (
        "androidx.activity:activity",
        ["androidx/activity"],
    ),
    "androidx.fragment_fragment": (
        "androidx.fragment:fragment",
        ["androidx/fragment"],
    ),
    "androidx.lifecycle_lifecycle-runtime": (
        "androidx.lifecycle:lifecycle-runtime",
        ["androidx/lifecycle"],
    ),
    "androidx.lifecycle_lifecycle-viewmodel": (
        "androidx.lifecycle:lifecycle-viewmodel",
        ["androidx/lifecycle"],
    ),
    "androidx.constraintlayout_constraintlayout": (
        "androidx.constraintlayout:constraintlayout",
        ["androidx/constraintlayout"],
    ),
    "androidx.recyclerview_recyclerview": (
        "androidx.recyclerview:recyclerview",
        ["androidx/recyclerview"],
    ),
    "androidx.preference_preference": (
        "androidx.preference:preference",
        ["androidx/preference"],
    ),
    "com.google.android.material_material": (
        "com.google.android.material:material",
        ["com/google/android/material"],
    ),
    "androidx.vectordrawable_vectordrawable": (
        "androidx.vectordrawable:vectordrawable",
        ["androidx/vectordrawable"],
    ),
    "androidx.drawerlayout_drawerlayout": (
        "androidx.drawerlayout:drawerlayout",
        ["androidx/drawerlayout"],
    ),
    "androidx.coordinatorlayout_coordinatorlayout": (
        "androidx.coordinatorlayout:coordinatorlayout",
        ["androidx/coordinatorlayout"],
    ),
    "androidx.savedstate_savedstate": (
        "androidx.savedstate:savedstate",
        ["androidx/savedstate"],
    ),
    "androidx.annotation_annotation": (
        "androidx.annotation:annotation",
        ["androidx/annotation"],
    ),
    "androidx.collection_collection": (
        "androidx.collection:collection",
        ["androidx/collection"],
    ),
    "androidx.arch.core_core-runtime": (
        "androidx.arch.core:core-runtime",
        ["androidx/arch/core"],
    ),
    "androidx.cursoradapter_cursoradapter": (
        "androidx.cursoradapter:cursoradapter",
        ["androidx/cursoradapter"],
    ),
    "androidx.customview_customview": (
        "androidx.customview:customview",
        ["androidx/customview"],
    ),
    "androidx.interpolator_interpolator": (
        "androidx.interpolator:interpolator",
        ["androidx/interpolator"],
    ),
    "androidx.loader_loader": (
        "androidx.loader:loader",
        ["androidx/loader"],
    ),
    "androidx.versionedparcelable_versionedparcelable": (
        "androidx.versionedparcelable:versionedparcelable",
        ["androidx/versionedparcelable"],
    ),
    "androidx.viewpager_viewpager": (
        "androidx.viewpager:viewpager",
        ["androidx/viewpager"],
    ),
    "androidx.emoji2_emoji2": (
        "androidx.emoji2:emoji2",
        ["androidx/emoji2"],
    ),
    "androidx.startup_startup-runtime": (
        "androidx.startup:startup-runtime",
        ["androidx/startup"],
    ),
    "androidx.tracing_tracing": (
        "androidx.tracing:tracing",
        ["androidx/tracing"],
    ),
    "androidx.profileinstaller_profileinstaller": (
        "androidx.profileinstaller:profileinstaller",
        ["androidx/profileinstaller"],
    ),
}

# Broad standard library prefixes that are pulled transitively by top-level deps
# (e.g., androidx.appcompat pulls core, lifecycle, kotlin-stdlib, etc.).
PRUNABLE_SUPPORT_PREFIXES = [
    "androidx/",
    "android/support/",
    "kotlin/",
    "kotlinx/",
    "org/intellij/lang/annotations/",
    "org/jetbrains/annotations/",
]


@dataclass
class DetectedLibrary:
    meta_name: str
    group_artifact: str
    version: str
    package_prefixes: list[str] = field(default_factory=list)

    @property
    def coordinate(self) -> str:
        return f"{self.group_artifact}:{self.version}"


@dataclass
class PruneReport:
    detected_libraries: list[DetectedLibrary] = field(default_factory=list)
    injected_coordinates: list[str] = field(default_factory=list)
    pruned_directories: list[str] = field(default_factory=list)
    files_before: int = 0
    files_after: int = 0
    unresolved_versions: list[str] = field(default_factory=list)


def fingerprint_apk_libraries(apk_path: Path) -> tuple[list[DetectedLibrary], list[str]]:
    """Extract exact Maven coordinates from META-INF/*.version inside the APK."""
    detected: list[DetectedLibrary] = []
    unresolved: list[str] = []
    seen_coords: set[str] = set()

    with zipfile.ZipFile(apk_path, "r") as zf:
        for name in sorted(zf.namelist()):
            if not name.startswith("META-INF/") or not name.endswith(".version"):
                continue
            stem = Path(name).stem  # e.g., androidx.appcompat_appcompat
            raw_ver = zf.read(name).decode("utf-8", errors="replace").strip()
            if not raw_ver:
                unresolved.append(stem)
                continue
            if stem in KNOWN_LIBRARIES:
                ga, prefixes = KNOWN_LIBRARIES[stem]
                coord = f"{ga}:{raw_ver}"
                if coord not in seen_coords:
                    seen_coords.add(coord)
                    detected.append(
                        DetectedLibrary(
                            meta_name=stem,
                            group_artifact=ga,
                            version=raw_ver,
                            package_prefixes=prefixes,
                        )
                    )
            elif "_" in stem and "." in stem:
                # Generic AndroidX/Maven META-INF pattern: <group>_<artifact>.version
                group, artifact = stem.rsplit("_", 1)
                ga = f"{group}:{artifact}"
                coord = f"{ga}:{raw_ver}"
                if coord not in seen_coords:
                    seen_coords.add(coord)
                    detected.append(
                        DetectedLibrary(
                            meta_name=stem,
                            group_artifact=ga,
                            version=raw_ver,
                            package_prefixes=[group.replace(".", "/")],
                        )
                    )
            else:
                unresolved.append(f"{stem}={raw_ver}")

    return detected, unresolved


def _count_java_files(java_root: Path) -> int:
    if not java_root.exists():
        return 0
    return sum(1 for _ in java_root.rglob("*.java"))


def _select_top_level_dependencies(detected: list[DetectedLibrary]) -> list[str]:
    """Choose verified top-level dependencies to inject into app/build.gradle."""
    # Prefer direct high-level libraries; Gradle resolves transitive deps cleanly.
    priority_prefixes = (
        "androidx.appcompat:appcompat:",
        "com.google.android.material:material:",
        "androidx.constraintlayout:constraintlayout:",
        "androidx.recyclerview:recyclerview:",
        "androidx.preference:preference:",
        "androidx.core:core:",
        "androidx.activity:activity:",
        "androidx.fragment:fragment:",
        "androidx.exifinterface:exifinterface:",
        "androidx.media:media:",
        "org.jetbrains.kotlin:kotlin-stdlib:",
        "com.google.code.gson:gson:",
        "io.reactivex:rxjava:",
        "io.reactivex:rxandroid:",
        "org.simpleframework:simple-xml:",
        "com.squareup.okhttp3:", "com.squareup.okio:", "com.squareup.retrofit2:", "joda-time:",
        "com.github.bumptech.glide:glide:",
    )
    selected: list[str] = []
    for lib in detected:
        coord = lib.coordinate
        if any(coord.startswith(p) for p in priority_prefixes) or lib.meta_name.startswith("maven:"):
            if coord not in selected:
                selected.append(coord)
    # If none of the priority ones matched, include all detected coords
    if not selected:
        selected = [lib.coordinate for lib in detected]
    return selected


# Well-known pure-Java third-party libraries that do not always ship META-INF/*.version
# Tuple: (marker_relative_file, package_prefix, maven_group_artifact, default_version)
PACKAGE_FINGERPRINT_LIBRARIES: list[tuple[str, str, str, str]] = [
    ("okhttp3/OkHttpClient.java", "okhttp3", "com.squareup.okhttp3:okhttp", "3.8.0"),
    ("okio/Buffer.java", "okio", "com.squareup.okio:okio", "1.13.0"),
    ("retrofit2/Retrofit.java", "retrofit2", "com.squareup.retrofit2:retrofit", "2.3.0"),
    ("retrofit2/adapter/rxjava/RxJavaCallAdapterFactory.java", "retrofit2/adapter/rxjava", "com.squareup.retrofit2:adapter-rxjava", "2.3.0"),
    ("retrofit2/converter/simplexml/SimpleXmlConverterFactory.java", "retrofit2/converter/simplexml", "com.squareup.retrofit2:converter-simplexml", "2.3.0"),
    ("org/joda/time/DateTimeZone.java", "org/joda/time", "joda-time:joda-time", "2.12.7"),
    ("com/google/gson/Gson.java", "com/google/gson", "com.google.code.gson:gson", "2.8.9"),
    ("rx/Observable.java", "rx", "io.reactivex:rxjava", "1.3.8"),
    ("rx/android/schedulers/AndroidSchedulers.java", "rx/android", "io.reactivex:rxandroid", "1.2.1"),
    ("org/simpleframework/xml/Serializer.java", "org/simpleframework/xml", "org.simpleframework:simple-xml", "2.7.1"),
    ("com/bumptech/glide/Glide.java", "com/bumptech/glide", "com.github.bumptech.glide:glide", "4.12.0"),
    ("androidx/exifinterface/media/ExifInterface.java", "androidx/exifinterface", "androidx.exifinterface:exifinterface", "1.3.7"),
    ("android/support/v4/media/MediaMetadataCompat.java", "android/support/v4/media", "androidx.media:media", "1.7.0"),
    ("kotlin/jvm/internal/Intrinsics.java", "kotlin", "org.jetbrains.kotlin:kotlin-stdlib", "1.9.22"),
]

# Transitive helper trees bundled with simple-xml (stax / dtd) that conflict on Android
EXTRA_PRUNE_WHEN_PRESENT: dict[str, list[str]] = {
    "org.simpleframework:simple-xml": ["com/bea/xml", "com/wutka/dtd", "javax/xml/stream"],
}


def prune_third_party_libraries(
    project_dir: Path,
    apk_path: Path,
    app_package: str,
    enable_maven_search: bool = True,
) -> PruneReport:
    """Prune verified third-party decompiled library trees and inject Maven coords."""
    java_root = project_dir / "app/src/main/java"
    files_before = _count_java_files(java_root)
    detected, unresolved = fingerprint_apk_libraries(apk_path)

    # Also check well-known pure-Java library markers (e.g., Gson, RxJava 1.x, Glide)
    seen_ga = {d.group_artifact for d in detected}
    if java_root.is_dir():
        for marker, prefix, ga, ver in PACKAGE_FINGERPRINT_LIBRARIES:
            if ga not in seen_ga and (java_root / marker).is_file():
                seen_ga.add(ga)
                detected.append(
                    DetectedLibrary(
                        meta_name=f"pkg:{prefix}",
                        group_artifact=ga,
                        version=ver,
                        package_prefixes=[prefix],
                    )
                )

    # Auto Maven Central Resolver for any remaining unpruned non-app third-party packages
    if enable_maven_search and java_root.is_dir():
        from redexter.stages.maven_resolver import resolve_unpruned_libraries
        cache_path = Path(__file__).resolve().parents[2] / "manifests/maven_cache.json"
        for mc in resolve_unpruned_libraries(java_root, app_package, cache_path=cache_path):
            ga = f"{mc.group_id}:{mc.artifact_id}"
            if ga not in seen_ga:
                seen_ga.add(ga)
                detected.append(
                    DetectedLibrary(
                        meta_name=f"maven:{mc.package_prefix}",
                        group_artifact=ga,
                        version=mc.version,
                        package_prefixes=[mc.package_prefix],
                    )
                )

    app_pkg_prefix = app_package.replace(".", "/").strip("/")
    pruned_dirs: list[str] = []

    if detected and java_root.is_dir():
        candidate_prefixes: set[str] = set()
        for lib in detected:
            for p in lib.package_prefixes:
                candidate_prefixes.add(p.strip("/"))
            for extra in EXTRA_PRUNE_WHEN_PRESENT.get(lib.group_artifact, []):
                candidate_prefixes.add(extra.strip("/"))
        # If androidx is detected, prune bundled androidx/kotlin support trees
        if any(lib.group_artifact.startswith("androidx.") for lib in detected):
            for p in PRUNABLE_SUPPORT_PREFIXES:
                candidate_prefixes.add(p.strip("/"))

        for rel_prefix in sorted(candidate_prefixes):
            # Never prune the app's own package tree!
            if app_pkg_prefix and (
                app_pkg_prefix == rel_prefix
                or app_pkg_prefix.startswith(rel_prefix + "/")
                or rel_prefix.startswith(app_pkg_prefix + "/")
            ):
                continue
            target = java_root / rel_prefix
            if target.is_dir():
                shutil.rmtree(target)
                pruned_dirs.append(rel_prefix)

    # Also remove decompiled R.java / BuildConfig.java in third-party trees if any remain
    injected = _select_top_level_dependencies(detected)
    build_gradle = project_dir / "app/build.gradle"
    if injected and build_gradle.is_file():
        text = build_gradle.read_text(encoding="utf-8")
        dep_lines = "\n".join(f"    implementation '{coord}'" for coord in injected)
        if re.search(r"dependencies\s*\{", text):
            # Insert missing dependencies inside existing dependencies { ... }
            def _inject(match: re.Match[str]) -> str:
                block = match.group(0)
                to_add = [
                    f"    implementation '{c}'"
                    for c in injected
                    if c not in block
                ]
                if not to_add:
                    return block
                return block[:-1] + "\n" + "\n".join(to_add) + "\n}"

            text = re.sub(r"dependencies\s*\{[^}]*\}", _inject, text, count=1, flags=re.S)
        else:
            text += f"\ndependencies {{\n{dep_lines}\n}}\n"
        build_gradle.write_text(text, encoding="utf-8")

    files_after = _count_java_files(java_root)
    return PruneReport(
        detected_libraries=detected,
        injected_coordinates=injected,
        pruned_directories=pruned_dirs,
        files_before=files_before,
        files_after=files_after,
        unresolved_versions=unresolved,
    )
