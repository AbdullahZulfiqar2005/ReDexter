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
    # APK metadata stems are internal Gradle module names, not Maven artifact IDs.
    "androidx.databinding_baseAdapters": (
        "androidx.databinding:databinding-adapters", ["androidx/databinding/adapters"]),
    "androidx.databinding_library": (
        "androidx.databinding:databinding-runtime", ["androidx/databinding"]),
    "androidx.databinding_databindingKtx": (
        "androidx.databinding:databinding-ktx", ["androidx/databinding/ktx"]),
    "androidx.databinding_viewbinding": (
        "androidx.databinding:viewbinding", ["androidx/viewbinding"]),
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
            if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", raw_ver) or not re.fullmatch(r"[A-Za-z0-9_.-]+", stem):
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
            elif stem.startswith("androidx.databinding_"):
                unresolved.append(f"{stem}={raw_ver}")
            elif "_" in stem and stem.startswith("androidx."):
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
        "androidx.work:work-runtime:", "androidx.sqlite:sqlite-framework:",
        "androidx.room:room-runtime:", "androidx.room:room-ktx:", "androidx.viewpager2:viewpager2:",
        "androidx.cardview:cardview:", "androidx.core:core-ktx:", "androidx.fragment:fragment-ktx:",
        "androidx.activity:activity-ktx:", "androidx.preference:preference-ktx:",
        "androidx.databinding:", "androidx.exifinterface:exifinterface:",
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
        if any(coord.startswith(p) for p in priority_prefixes) or lib.meta_name.startswith(("maven:", "pkg:")):
            if coord not in selected:
                selected.append(coord)
    # If none of the priority ones matched, include all detected coords
    if not selected:
        selected = [lib.coordinate for lib in detected]
    return selected


# Well-known pure-Java third-party libraries that do not always ship META-INF/*.version
# Tuple: (marker_relative_file, package_prefix, maven_group_artifact, default_version)
PACKAGE_FINGERPRINT_LIBRARIES: list[tuple[str, str, str, str]] = [
    ("androidx/room/RoomDatabase.java", "androidx/room", "androidx.room:room-runtime", "2.6.1"),
    ("androidx/viewpager2/widget/ViewPager2.java", "androidx/viewpager2", "androidx.viewpager2:viewpager2", "1.1.0"),
    ("androidx/preference/Preference.java", "androidx/preference", "androidx.preference:preference", "1.2.1"),
    ("androidx/cardview/widget/CardView.java", "androidx/cardview", "androidx.cardview:cardview", "1.0.0"),
    ("androidx/core/os/BundleKt.java", "androidx/core", "androidx.core:core-ktx", "1.15.0"),
    ("androidx/activity/ActivityViewModelLazyKt.java", "androidx/activity", "androidx.activity:activity-ktx", "1.9.3"),
    ("androidx/fragment/app/FragmentViewModelLazyKt.java", "androidx/fragment", "androidx.fragment:fragment-ktx", "1.6.2"),
    ("androidx/viewbinding/ViewBinding.java", "androidx/viewbinding", "androidx.databinding:viewbinding", "8.7.3"),
    ("kotlinx/android/extensions/CacheImplementation.java", "kotlinx/android/extensions",
     "org.jetbrains.kotlin:kotlin-android-extensions-runtime", "1.9.22"),
    ("kotlinx/android/parcel/Parcelize.java", "kotlinx/android/parcel",
     "org.jetbrains.kotlin:kotlin-android-extensions-runtime", "1.9.22"),
    ("kotlinx/parcelize/Parcelize.java", "kotlinx/parcelize", "org.jetbrains.kotlin:kotlin-parcelize-runtime", "1.9.22"),
    ("kotlinx/coroutines/Job.java", "kotlinx/coroutines", "org.jetbrains.kotlinx:kotlinx-coroutines-android", "1.7.3"),
    ("com/google/zxing/BarcodeFormat.java", "com/google/zxing", "com.google.zxing:core", "3.4.1"),
    ("org/jspecify/annotations/Nullable.java", "org/jspecify", "org.jspecify:jspecify", "1.0.0"),
    ("com/google/errorprone/annotations/CanIgnoreReturnValue.java", "com/google/errorprone/annotations", "com.google.errorprone:error_prone_annotations", "2.23.0"),
    ("com/ibm/icu/text/CharsetDetector.java", "com/ibm/icu", "com.ibm.icu:icu4j", "75.1"),
    ("org/commonmark/Extension.java", "org/commonmark", "org.commonmark:commonmark", "0.24.0"),
    ("org/nibor/autolink/LinkExtractor.java", "org/nibor/autolink", "org.nibor.autolink:autolink", "0.11.0"),
    ("com/github/mikephil/charting/charts/Chart.java", "com/github/mikephil/charting", "com.github.PhilJay:MPAndroidChart", "v3.1.0"),
    ("androidx/work/Worker.java", "androidx/work", "androidx.work:work-runtime", "2.9.1"),
    ("androidx/sqlite/db/framework/FrameworkSQLiteDatabase.java", "androidx/sqlite", "androidx.sqlite:sqlite-framework", "2.4.0"),
    ("androidx/databinding/ViewDataBinding.java", "androidx/databinding", "androidx.databinding:databinding-runtime", "8.7.3"),
    ("androidx/databinding/adapters/TextViewBindingAdapter.java", "androidx/databinding/adapters", "androidx.databinding:databinding-adapters", "8.7.3"),
    ("androidx/appcompat/app/AppCompatActivity.java", "androidx/appcompat", "androidx.appcompat:appcompat", "1.7.0"),
    ("androidx/core/content/ContextCompat.java", "androidx/core", "androidx.core:core", "1.15.0"),
    ("com/google/android/material/button/MaterialButton.java", "com/google/android/material", "com.google.android.material:material", "1.12.0"),
    ("androidx/recyclerview/widget/RecyclerView.java", "androidx/recyclerview", "androidx.recyclerview:recyclerview", "1.3.2"),
    ("androidx/constraintlayout/widget/ConstraintLayout.java", "androidx/constraintlayout", "androidx.constraintlayout:constraintlayout", "2.2.0"),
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
    "org.jetbrains.kotlin:kotlin-android-extensions-runtime": ["kotlinx/android/extensions", "kotlinx/android/parcel"],
    "org.simpleframework:simple-xml": ["com/bea/xml", "com/wutka/dtd", "javax/xml/stream"],
}


def prune_third_party_libraries(
    project_dir: Path,
    apk_path: Path,
    app_package: str,
    enable_maven_search: bool = False,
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

    gdx = java_root / "com/badlogic/gdx"
    version_java = gdx / "Version.java"
    if version_java.is_file():
        version = re.search(r'\bString VERSION = "(\d+\.\d+\.\d+)";', version_java.read_text())
        if version and not (gdx / "backends").exists():
            detected.append(DetectedLibrary("pkg:gdx", "com.badlogicgames.gdx:gdx", version[1], ["com/badlogic/gdx"]))
            if (gdx / "physics/box2d/World.java").is_file():
                detected.append(DetectedLibrary("pkg:box2d", "com.badlogicgames.gdx:gdx-box2d", version[1],
                                                ["com/badlogic/gdx/physics/box2d"]))
    # Resolve extensions separately. A class from the base jar does not prove
    # that all subpackages are provided by that artifact.
    if "org.commonmark:commonmark" in seen_ga:
        for suffix in ("autolink", "gfm-strikethrough", "gfm-tables",
                       "heading-anchor", "ins", "task-list-items", "yaml-front-matter"):
            sub = suffix.removeprefix("yaml-").replace("-", "/")
            if (java_root / "org/commonmark/ext" / sub).is_dir():
                detected.append(DetectedLibrary("pkg:commonmark-ext", "org.commonmark:commonmark-ext-" + suffix,
                                                "0.24.0", ["org/commonmark/ext/" + sub]))
    # Prefer the runtime version found in the APK when recovering Room's
    # Kotlin extension methods. This module is distinct from room-runtime.
    room = next((lib for lib in detected if lib.group_artifact == "androidx.room:room-runtime"), None)
    if room and "androidx.room:room-ktx" not in seen_ga and (java_root / "androidx/room/CoroutinesRoom.java").is_file():
        detected.append(DetectedLibrary("pkg:room-ktx", "androidx.room:room-ktx", room.version, ["androidx/room"]))
    # Search matches can be shaded jars. Keep discoveries advisory until verified.
    if enable_maven_search and java_root.is_dir():
        from redexter.stages.maven_resolver import resolve_unpruned_libraries
        for mc in resolve_unpruned_libraries(java_root, app_package):
            unresolved.append(f"candidate {mc.package_prefix} {mc.coordinate}")

    app_pkg_prefix = app_package.replace(".", "/").strip("/")
    def overlaps(prefix):
        return (app_pkg_prefix == prefix or app_pkg_prefix.startswith(prefix + "/")
                or prefix.startswith(app_pkg_prefix + "/"))
    detected = [lib for lib in detected if not any(overlaps(prefix) for prefix in lib.package_prefixes)]
    injected = _select_top_level_dependencies(detected)
    # Some optional AndroidX modules have version markers, but aren't pulled in
    # by appcompat. Require both the APK's version and a surviving source import.
    optional = {"androidx.documentfile:documentfile", "androidx.tracing:tracing",
                "androidx.localbroadcastmanager:localbroadcastmanager",
                "androidx.swiperefreshlayout:swiperefreshlayout", "androidx.transition:transition",
                "androidx.drawerlayout:drawerlayout", "androidx.coordinatorlayout:coordinatorlayout",
                "androidx.emoji2:emoji2", "androidx.viewpager:viewpager", "androidx.loader:loader"}
    missing = {lib.group_artifact.split(":")[0]: lib.coordinate for lib in detected
               if lib.group_artifact in optional and lib.coordinate not in injected}
    if missing:
        for source in java_root.rglob("*.java"):
            if source.relative_to(java_root).parts[0] == "androidx":
                continue
            for namespace in re.findall(r"(?m)^import (?:static )?(androidx\.\w+)\.", source.read_text()):
                if namespace in missing:
                    injected.append(missing.pop(namespace))
            if not missing:
                break
        injected.sort()
    pruned_dirs: list[str] = []

    if detected and java_root.is_dir():
        candidate_prefixes: set[str] = set()
        for lib in detected:
            if lib.coordinate not in injected:
                continue
            for p in lib.package_prefixes:
                candidate_prefixes.add(p.strip("/"))
            for extra in EXTRA_PRUNE_WHEN_PRESENT.get(lib.group_artifact, []):
                candidate_prefixes.add(extra.strip("/"))
        # If androidx is detected, prune bundled androidx/kotlin support trees
        if any(c.startswith("androidx.") for c in injected):
            for p in PRUNABLE_SUPPORT_PREFIXES:
                candidate_prefixes.add(p.strip("/"))

        # These sources are generated by the app or supplied separately from
        # the pinned runtime. They can sit inside a package otherwise replaced.
        protected = ("androidx/databinding/DataBindingComponent.java", "android/support/iosched",
                     "com/google/zxing/client/android", "com/google/zxing/integration/android")

        def prune_children(directory):
            for entry in directory.iterdir():
                rel = entry.relative_to(java_root).as_posix()
                if rel in protected or overlaps(rel):
                    continue
                if entry.is_dir() and any(p.startswith(rel + "/") for p in protected):
                    prune_children(entry)
                elif entry.is_dir():
                    shutil.rmtree(entry)
                else:
                    entry.unlink()

        for rel_prefix in sorted(candidate_prefixes):
            if any(rel_prefix == p or rel_prefix.startswith(p + "/") for p in protected):
                continue
            # Never prune the app's own package tree!
            if app_pkg_prefix and (
                app_pkg_prefix == rel_prefix
                or app_pkg_prefix.startswith(rel_prefix + "/")
                or rel_prefix.startswith(app_pkg_prefix + "/")
            ):
                continue
            target = java_root / rel_prefix
            if target.is_dir():
                kept = [p for p in protected if p.startswith(rel_prefix + "/") and (java_root / p).exists()]
                if kept:
                    prune_children(target)
                    pruned_dirs.append(rel_prefix + " (kept " + ", ".join(kept) + ")")
                    continue
                if rel_prefix == "org/commonmark":
                    for entry in target.iterdir():
                        if entry.name != "ext":
                            if entry.is_dir():
                                shutil.rmtree(entry)
                            else:
                                entry.unlink()
                    pruned_dirs.append("org/commonmark (except ext)")
                    continue
                shutil.rmtree(target)
                pruned_dirs.append(rel_prefix)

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
