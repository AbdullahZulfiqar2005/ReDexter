"""Stage 2: Deterministic project, Gradle, Manifest, and Resource stabilization."""

from __future__ import annotations

import re
import shutil
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path

from redexter.config import Toolchain
from redexter.stages.enums import restore_enum
from redexter.stages.builder import BuildResult, ensure_local_properties, run_gradle_task
from redexter.stages.pruner import PruneReport, prune_third_party_libraries


@dataclass
class StabilizationReport:
    work_dir: Path
    app_package: str
    compile_sdk: int
    min_sdk: int
    target_sdk: int
    actions: list[str] = field(default_factory=list)
    prune_report: PruneReport | None = None
    resource_build: BuildResult | None = None
    javac_build: BuildResult | None = None
    assemble_build: BuildResult | None = None


def parse_manifest_package(manifest_path: Path) -> str:
    if not manifest_path.is_file():
        return ""
    try:
        tree = ET.parse(manifest_path)
        root = tree.getroot()
        return root.attrib.get("package", "")
    except ET.ParseError:
        text = manifest_path.read_text(encoding="utf-8", errors="replace")
        m = re.search(r'package\s*=\s*"([^"]+)"', text)
        return m.group(1) if m else ""


def parse_apktool_sdk_info(decoded_dir: Path, installed_max_sdk: int = 34) -> tuple[int, int, int]:
    """Read minSdk / targetSdk from apktool.yml and clamp compileSdk to installed SDK."""
    yml = decoded_dir / "apktool.yml"
    min_sdk, target_sdk, compile_sdk = 24, 34, installed_max_sdk
    if not yml.is_file():
        return min_sdk, target_sdk, compile_sdk
    text = yml.read_text(encoding="utf-8", errors="replace")
    m_min = re.search(r"minSdkVersion:\s*['\"]?(\d+)", text)
    m_tgt = re.search(r"targetSdkVersion:\s*['\"]?(\d+)", text)
    if m_min:
        min_sdk = int(m_min.group(1))
    if m_tgt:
        target_sdk = int(m_tgt.group(1))
    min_sdk = max(min_sdk, 21)
    compile_sdk = min(max(target_sdk, 35), installed_max_sdk)
    # Preserve the original target even when the installed compile SDK is older.
    return min_sdk, target_sdk, compile_sdk


def detect_installed_max_sdk(toolchain: Toolchain) -> int:
    platforms_dir = Path(toolchain.android_sdk) / "platforms" if toolchain.android_sdk else None
    if not platforms_dir or not platforms_dir.is_dir():
        return 34
    versions = []
    for p in platforms_dir.iterdir():
        m = re.match(r"^android-(\d+)$", p.name)
        if m:
            versions.append(int(m.group(1)))
    return max(versions) if versions else 34


def _fix_jadx_synthetic_lambda_f0(java_root: Path) -> tuple[int, int]:
    """Rule 9: Rewrite JADX synthetic `this.f$0` (member access or bare argument) inside
    `// from class: ...$$ExternalSyntheticLambda` anonymous classes to `<EnclosingClass>.this`.
    """
    if not java_root.is_dir():
        return 0, 0
    header_re = re.compile(r"//\s*from class:\s*[\w.$]*\.([A-Za-z_]\w*)\$\$ExternalSyntheticLambda\d+")
    f0_re = re.compile(r"\bthis\.f\$0\b")
    files_changed = 0
    replacements = 0
    for jf in java_root.rglob("*.java"):
        text = jf.read_text(encoding="utf-8", errors="replace")
        if "this.f$0" not in text or "ExternalSyntheticLambda" not in text:
            continue
        lines = text.splitlines(keepends=True)
        changed = False
        active_owner: str | None = None
        window = 0
        for i, ln in enumerate(lines):
            m = header_re.search(ln)
            if m:
                owner = m.group(1)
                if "$" not in owner:
                    active_owner = owner
                    window = 12
                continue
            if active_owner and window > 0:
                if "this.f$0" in ln:
                    new_ln, cnt = f0_re.subn(f"{active_owner}.this", ln)
                    if cnt:
                        lines[i] = new_ln
                        replacements += cnt
                        changed = True
                window -= 1
                if window == 0:
                    active_owner = None
        if changed:
            jf.write_text("".join(lines), encoding="utf-8")
            files_changed += 1
    return files_changed, replacements


def _remove_dead_anonymous_class_self_refs(java_root: Path) -> tuple[int, int]:
    """Rule 12: Remove dead JADX self-reference lines `AnonymousClassN anonymousClassM = AnonymousClassN.this;`
    when `anonymousClassM` is never referenced anywhere else in the file.
    """
    if not java_root.is_dir():
        return 0, 0
    decl_re = re.compile(r"^\s*(AnonymousClass\d+)\s+(anonymousClass\d+)\s*=\s*\1\.this;\s*$")
    files_changed = 0
    removed = 0
    for jf in java_root.rglob("*.java"):
        text = jf.read_text(encoding="utf-8", errors="replace")
        if "AnonymousClass" not in text or ".this;" not in text:
            continue
        lines = text.splitlines(keepends=True)
        new_lines: list[str] = []
        changed = False
        for ln in lines:
            m = decl_re.match(ln)
            if m:
                var_name = m.group(2)
                if len(re.findall(rf"\b{re.escape(var_name)}\b", text)) == 1:
                    removed += 1
                    changed = True
                    continue
            new_lines.append(ln)
        if changed:
            jf.write_text("".join(new_lines), encoding="utf-8")
            files_changed += 1
    return files_changed, removed


def _remove_bogus_anonymous_super_calls(java_root: Path) -> tuple[int, int]:
    """Rule 13: Remove bogus `{ super(...); }` initializer blocks or bare `super(...);` lines
    emitted by JADX inside anonymous subclasses immediately after
    `/* JADX WARN: 'super' call moved to the top of the method`.
    """
    if not java_root.is_dir():
        return 0, 0
    marker = "/* JADX WARN: 'super' call moved to the top of the method"
    block_re = re.compile(
        r"(/\* JADX WARN: 'super' call moved to the top of the method[^\n]*\*/\s*\n)"
        r"([ \t]*\{\s*\n[ \t]*super\([^;\n]*\);\s*\n[ \t]*\}\s*\n)"
    )
    inline_re = re.compile(
        r"(/\* JADX WARN: 'super' call moved to the top of the method[^\n]*\*/\s*\n)"
        r"([ \t]*super\([^;\n]*\);\s*\n)"
    )
    files_changed = 0
    removed = 0
    for jf in java_root.rglob("*.java"):
        text = jf.read_text(encoding="utf-8", errors="replace")
        if marker not in text:
            continue
        new_text, c1 = block_re.subn(r"\1", text)
        new_text, c2 = inline_re.subn(r"\1", new_text)
        total = c1 + c2
        if total > 0:
            jf.write_text(new_text, encoding="utf-8")
            files_changed += 1
            removed += total
    return files_changed, removed


def _rewrite_kotlin_synthetic_defaults(java_root: Path) -> tuple[int, int]:
    """Rule 14: Rewrite Kotlin 1.9 synthetic `$default` stdlib calls (rejected by javac)
    to their public non-synthetic Kotlin stdlib overloads.
    """
    if not java_root.is_dir():
        return 0, 0
    patterns: list[tuple[re.Pattern[str], str]] = [
        # StringsKt.split$default((CharSequence) x, new String[]{sep}, false, 0, 6, (Object) null)
        (
            re.compile(
                r"StringsKt\.split\$default\(([^;]+?),\s*(false|true),\s*(\d+),\s*6,\s*(?:\(Object\)\s*)?null\)"
            ),
            r"StringsKt.split(\1, \2, \3)",
        ),
        # StringsKt.contains$default((CharSequence) a, (CharSequence) b, false, 2, (Object) null)
        (
            re.compile(
                r"StringsKt\.contains\$default\(([^;]+?),\s*(false|true),\s*2,\s*(?:\(Object\)\s*)?null\)"
            ),
            r"StringsKt.contains(\1, \2)",
        ),
        # StringsKt.replace$default(a, b, c, false, 4, (Object) null)
        (
            re.compile(
                r"StringsKt\.replace\$default\(([^;]+?),\s*(false|true),\s*4,\s*(?:\(Object\)\s*)?null\)"
            ),
            r"StringsKt.replace(\1, \2)",
        ),
        # CollectionsKt.joinToString$default(a, sep, null, null, 0, null, null, 62, null)
        (
            re.compile(
                r'CollectionsKt\.joinToString\$default\(([^,]+),\s*("(?:\\.|[^"\\])*"|[^,]+),\s*null,\s*null,\s*0,\s*null,\s*null,\s*62,\s*(?:\(Object\)\s*)?null\)'
            ),
            r'CollectionsKt.joinToString(\1, \2, "", "", -1, "...", null)',
        ),
    ]
    files_changed = 0
    rewrites = 0
    for jf in java_root.rglob("*.java"):
        text = jf.read_text(encoding="utf-8", errors="replace")
        if "$default(" not in text:
            continue
        new_text = text
        file_count = 0
        for pat, repl in patterns:
            new_text, cnt = pat.subn(repl, new_text)
            file_count += cnt
        if file_count > 0:
            jf.write_text(new_text, encoding="utf-8")
            files_changed += 1
            rewrites += file_count
    return files_changed, rewrites


def _restore_desugared_jdk_libs(java_root: Path) -> tuple[int, int]:
    """Rule 7: Prune decompiled D8 coreLibraryDesugaring `j$/` tree and restore `java.*` imports/calls."""
    if not java_root.is_dir():
        return 0, 0
    j_dir = java_root / "j$"
    pruned = 0
    if j_dir.is_dir():
        pruned += sum(1 for _ in j_dir.rglob("*.java"))
        shutil.rmtree(j_dir)
    # Also prune decompiled JDK java/* stubs (e.g., java/util/function/*) that collide with java.base on JDK 17+
    jdk_stub_dir = java_root / "java"
    if jdk_stub_dir.is_dir():
        pruned += sum(1 for _ in jdk_stub_dir.rglob("*.java"))
        shutil.rmtree(jdk_stub_dir)
    if pruned == 0:
        return 0, 0

    rewritten = 0
    replacements = [
        ("import j$.util.DesugarTimeZone;", "import java.util.TimeZone;"),
        ("DesugarTimeZone.", "TimeZone."),
        ("import j$.util.DesugarArrays;", "import java.util.Arrays;"),
        ("DesugarArrays.", "Arrays."),
        ("import j$.util.DesugarCollections;", "import java.util.Collections;"),
        ("DesugarCollections.", "Collections."),
        ("Stream.CC.", "Stream."),
        ("import j$.util.function.BiFunction$CC;\n", ""),
        ("BiFunction$CC.$default$andThen(this, ", "java.util.function.BiFunction.super.andThen("),
        ("import j$.util.function.Function$CC;\n", ""),
        ("Function$CC.$default$andThen(this, ", "java.util.function.Function.super.andThen("),
        ("Function$CC.$default$compose(this, ", "java.util.function.Function.super.compose("),
        ("j$.", "java."),
    ]
    for jf in java_root.rglob("*.java"):
        txt = jf.read_text(encoding="utf-8", errors="replace")
        if "j$." not in txt and "Desugar" not in txt and "Function$CC" not in txt and "Stream.CC." not in txt:
            continue
        new_txt = txt
        for old, new in replacements:
            new_txt = new_txt.replace(old, new)
        if new_txt != txt:
            jf.write_text(new_txt, encoding="utf-8")
            rewritten += 1
    return pruned, rewritten


def _sync_styles_from_apktool(work_res_dir: Path, decoded_res_dir: Path) -> int:
    """Rule 6: Replace JADX's values*/styles.xml (which emit raw hex flags like 0x800013)
    with Apktool's properly decoded values*/styles.xml (which preserve symbolic flag/enum names).
    """
    if not work_res_dir.is_dir() or not decoded_res_dir.is_dir():
        return 0
    synced = 0
    for dec_style in decoded_res_dir.glob("values*/styles.xml"):
        rel = dec_style.relative_to(decoded_res_dir)
        dst = work_res_dir / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(dec_style, dst)
        synced += 1
    return synced


def _restore_nine_patch_from_apktool(work_res_dir: Path, decoded_res_dir: Path) -> int:
    """Rule 2: Replace JADX's raw compiled .9.png files with Apktool's properly decoded .9.png files."""
    if not work_res_dir.is_dir() or not decoded_res_dir.is_dir():
        return 0
    restored = 0
    for nine_patch in work_res_dir.rglob("*.9.png"):
        rel = nine_patch.relative_to(work_res_dir)
        cand = decoded_res_dir / rel
        if cand.is_file():
            shutil.copy2(cand, nine_patch)
            restored += 1
        else:
            # Try stripping -v* qualifier mismatch or removing un-decodable .9.png if absent
            alt_matches = list(decoded_res_dir.rglob(nine_patch.name))
            if len(alt_matches) == 1:
                shutil.copy2(alt_matches[0], nine_patch)
                restored += 1
    return restored


def _sanitize_jadx_xml_floats(res_dir: Path) -> int:
    """Rule 4: Fix JADX locale-formatted comma floats in vector XMLs (e.g. '1,204.7059' -> '1204.7059')."""
    if not res_dir.is_dir():
        return 0
    fixed = 0
    float_attr_re = re.compile(
        r'((?:viewportWidth|viewportHeight|width|height|translateX|translateY|scaleX|scaleY|pivotX|pivotY|rotation)\s*=\s*")(\d{1,3}(?:,\d{3})+(?:\.\d+)?)(dp|dip|px|sp|")'
    )
    for xml_file in res_dir.rglob("*.xml"):
        if xml_file.parent.name.startswith("values"):
            continue
        text = xml_file.read_text(encoding="utf-8", errors="replace")
        new_text, count = float_attr_re.subn(
            lambda m: m.group(1) + m.group(2).replace(",", "") + m.group(3),
            text,
        )
        if count > 0:
            xml_file.write_text(new_text, encoding="utf-8")
            fixed += count
    return fixed


def _restore_declare_styleables_from_r_java(java_root: Path, res_dir: Path, app_package: str) -> int:
    """Rule 8: Reconstruct <declare-styleable> XML from JADX's app R.java before deleting R.java.

    JADX decompiles custom styleable int[] arrays into R.java, while apktool/JADX attrs.xml only
    declares standalone <attr> entries. Generating res/values/redexter_styleables.xml lets aapt2
    regenerate R.styleable.* cleanly.
    """
    if not app_package or not java_root.is_dir() or not res_dir.is_dir():
        return 0
    r_java = java_root / app_package.replace(".", "/") / "R.java"
    if not r_java.is_file():
        return 0
    text = r_java.read_text(encoding="utf-8", errors="replace")
    m = re.search(r"class\s+styleable\s*\{(.*?)\n    \}", text, re.S)
    if not m:
        return 0
    block = m.group(1)
    # Collect app-defined attr names from res/values/attrs.xml so we only reference real attrs
    known_attrs: set[str] = set()
    for af in res_dir.glob("values*/attrs.xml"):
        try:
            root = ET.parse(af).getroot()
            for ch in root:
                if ch.tag == "attr" and "name" in ch.attrib:
                    known_attrs.add(ch.attrib["name"])
        except ET.ParseError:
            pass

    arr_re = re.compile(r"public\s+static\s+final\s+int\[\]\s+(\w+)\s*=\s*\{([^}]+)\};")
    xml_blocks: list[str] = []
    for am in arr_re.finditer(block):
        sname = am.group(1)
        items_raw = am.group(2)
        attrs: list[str] = []
        for tok in items_raw.split(","):
            tok = tok.strip()
            if re.fullmatch(r"R\.attr\.\w+", tok):
                aname = tok.removeprefix("R.attr.")
                if not known_attrs or aname in known_attrs:
                    attrs.append(f'        <attr name="{aname}" />')
            elif re.fullmatch(r"android\.R\.attr\.\w+", tok):
                aname = tok.removeprefix("android.R.attr.")
                attrs.append(f'        <attr name="android:{aname}" />')
        if attrs and len(attrs) == len(items_raw.split(",")):
            xml_blocks.append(f'    <declare-styleable name="{sname}">\n' + "\n".join(attrs) + "\n    </declare-styleable>")

    if not xml_blocks:
        return 0
    out_xml = res_dir / "values/redexter_styleables.xml"
    out_xml.parent.mkdir(parents=True, exist_ok=True)
    out_xml.write_text('<?xml version="1.0" encoding="utf-8"?>\n<resources>\n' + "\n".join(xml_blocks) + "\n</resources>\n", encoding="utf-8")
    return len(xml_blocks)


def _preserve_custom_buildconfig_fields(java_root: Path, app_package: str, app_gradle: Path) -> int:
    """Rule 10: Extract custom `public static final` fields from decompiled app BuildConfig.java
    (e.g. `BUILT`, `GIT_HASH`) and emit `buildConfigField` entries into `app/build.gradle`
    before deleting decompiled BuildConfig.java.
    """
    bc = java_root / app_package.replace(".", "/") / "BuildConfig.java"
    if not bc.is_file() or not app_gradle.is_file():
        return 0
    standard = {"DEBUG", "APPLICATION_ID", "BUILD_TYPE", "FLAVOR", "VERSION_CODE", "VERSION_NAME"}
    text = bc.read_text(encoding="utf-8", errors="replace")
    field_re = re.compile(
        r"public\s+static\s+final\s+(String|boolean|int|long)\s+([A-Z0-9_]+)\s*=\s*([^;]+);"
    )
    entries: list[str] = []
    for m in field_re.finditer(text):
        ftype, fname, fval = m.group(1), m.group(2), m.group(3).strip()
        if fname in standard:
            continue
        if not re.fullmatch(r'"(?:[^"\\\n]|\\.)*"|true|false|-?(?:0[xX][\da-fA-F]+|\d+)[Ll]?', fval):
            continue
        literal = fval.replace("\\", "\\\\").replace("'", "\\'")
        entries.append(f"        buildConfigField '{ftype}', '{fname}', '{literal}'")
    if not entries:
        return 0
    gtext = app_gradle.read_text(encoding="utf-8")
    marker = "        multiDexEnabled true\n"
    if marker in gtext:
        gtext = gtext.replace(marker, marker + "\n".join(entries) + "\n", 1)
        app_gradle.write_text(gtext, encoding="utf-8")
        return len(entries)
    return 0


def _remove_decompiled_r_and_buildconfig(java_root: Path, app_package: str) -> list[str]:
    """Remove JADX-decompiled app R.java and BuildConfig.java so aapt2/AGP generates fresh ones.
    Only removes R.java / BuildConfig.java inside `app_package` (not unpruned third-party libs).
    """
    removed: list[str] = []
    if not java_root.is_dir():
        return removed
    pkg_dir = java_root / app_package.replace(".", "/")
    if not pkg_dir.is_dir():
        return removed
    for name in ("R.java", "BuildConfig.java"):
        p = pkg_dir / name
        if p.is_file():
            p.unlink()
            removed.append(str(p.relative_to(java_root)))
    return removed


def _clean_manifest_package_attr(manifest_path: Path) -> bool:
    """AGP 8+ requires namespace in build.gradle instead of package= in AndroidManifest.xml."""
    if not manifest_path.is_file():
        return False
    text = manifest_path.read_text(encoding="utf-8", errors="replace")
    new_text = re.sub(r'\s+package="[^"]+"', "", text, count=1)
    # Also remove compileSdkVersion / platformBuildVersionCode attributes that may confuse aapt2
    new_text = re.sub(r'\s+android:compileSdkVersion="[^"]+"', "", new_text)
    new_text = re.sub(r'\s+android:compileSdkVersionCodename="[^"]+"', "", new_text)
    new_text = re.sub(r'\s+platformBuildVersionCode="[^"]+"', "", new_text)
    new_text = re.sub(r'\s+platformBuildVersionName="[^"]+"', "", new_text)
    if new_text != text:
        manifest_path.write_text(new_text, encoding="utf-8")
        return True
    return False


def _sync_gradle_wrapper(work_dir: Path, reference_wrapper_dir: Path | None) -> bool:
    """Copy a known-good Gradle wrapper (AGP 8.7.3 + Gradle 8.10.2) into the work dir."""
    if reference_wrapper_dir is None:
        return False
    gradlew = reference_wrapper_dir / "gradlew"
    wrapper_dir = reference_wrapper_dir / "gradle/wrapper"
    if not gradlew.is_file() or not wrapper_dir.is_dir():
        return False
    shutil.copy2(gradlew, work_dir / "gradlew")
    if (reference_wrapper_dir / "gradlew.bat").exists():
        shutil.copy2(reference_wrapper_dir / "gradlew.bat", work_dir / "gradlew.bat")
    (work_dir / "gradlew").chmod(0o755)
    dst_wrapper = work_dir / "gradle/wrapper"
    if dst_wrapper.exists():
        shutil.rmtree(dst_wrapper)
    shutil.copytree(wrapper_dir, dst_wrapper)
    return True


def _write_stabilized_gradle_files(
    work_dir: Path,
    app_package: str,
    compile_sdk: int,
    min_sdk: int,
    target_sdk: int,
) -> None:
    """Write clean, Java-21/AGP-8.7.3 compatible Gradle build files."""
    (work_dir / "settings.gradle").write_text(
        "pluginManagement {\n"
        "    repositories {\n"
        "        google()\n"
        "        mavenCentral()\n"
        "        gradlePluginPortal()\n"
        "    }\n"
        "}\n"
        "dependencyResolutionManagement {\n"
        "    repositoriesMode.set(RepositoriesMode.FAIL_ON_PROJECT_REPOS)\n"
        "    repositories {\n"
        "        google()\n"
        "        mavenCentral()\n"
        "        maven { url 'https://jitpack.io' }\n"
        "    }\n"
        "}\n"
        'rootProject.name = "ReconstructedApp"\n'
        'include(":app")\n',
        encoding="utf-8",
    )
    (work_dir / "build.gradle").write_text(
        "plugins {\n"
        "    id 'com.android.application' version '8.7.3' apply false\n"
        "}\n",
        encoding="utf-8",
    )
    (work_dir / "gradle.properties").write_text(
        "org.gradle.jvmargs=-Xmx1280m -Dfile.encoding=UTF-8\n"
        "org.gradle.workers.max=2\n"
        "org.gradle.parallel=false\n"
        "org.gradle.caching=false\n"
        "android.nonFinalResIds=false\n"
        "android.useAndroidX=true\n"
        "android.nonTransitiveRClass=false\n"
        "android.suppressUnsupportedCompileSdk=36,37\n",
        encoding="utf-8",
    )
    (work_dir / "app/build.gradle").write_text(
        "plugins {\n"
        "    id 'com.android.application'\n"
        "}\n\n"
        "android {\n"
        f"    namespace '{app_package}'\n"
        f"    compileSdk {compile_sdk}\n\n"
        "    defaultConfig {\n"
        f'        applicationId "{app_package}"\n'
        f"        minSdk {min_sdk}\n"
        f"        targetSdk {target_sdk}\n"
        "        versionCode 1\n"
        '        versionName "1.0"\n'
        "        multiDexEnabled true\n"
        "        vectorDrawables.useSupportLibrary = true\n"
        "    }\n\n"
        "    compileOptions {\n"
        "        coreLibraryDesugaringEnabled true\n"
        "        sourceCompatibility JavaVersion.VERSION_17\n"
        "        targetCompatibility JavaVersion.VERSION_17\n"
        "    }\n\n"
        "    buildFeatures {\n"
        "        buildConfig true\n"
        "    }\n\n"
        "    packaging {\n"
        "        resources {\n"
        "            pickFirsts += ['META-INF/LICENSE*', 'META-INF/NOTICE*', 'META-INF/DEPENDENCIES']\n"
        "        }\n"
        "    }\n"
        "}\n\n"
        "dependencies {\n"
        "    coreLibraryDesugaring 'com.android.tools:desugar_jdk_libs:2.0.4'\n"
        "    implementation platform('org.jetbrains.kotlin:kotlin-bom:1.9.22')\n"
        "    implementation 'org.jetbrains.kotlin:kotlin-stdlib:1.9.22'\n"
        "}\n\n"
        "configurations.all {\n"
        "    exclude group: 'org.jetbrains', module: 'annotations-java5'\n"
        "    exclude group: 'org.realityforge.org.jetbrains.annotations'\n"
        "    resolutionStrategy {\n"
        "        force 'androidx.core:core:1.15.0'\n"
        "        force 'androidx.core:core-ktx:1.15.0'\n"
        "        force 'androidx.activity:activity:1.9.3'\n"
        "        force 'androidx.activity:activity-ktx:1.9.3'\n"
        "    }\n"
        "}\n",
        encoding="utf-8",
    )


def _sanitize_values_apostrophes(res_dir: Path) -> int:
    """Rule 11: Escape unescaped apostrophes in values*/strings.xml and plurals.xml emitted by JADX."""
    if not res_dir.is_dir():
        return 0
    fixed_files = 0
    unescaped_apos = re.compile(r"(?<!\\)'")
    for name in ("strings.xml", "plurals.xml"):
        for vf in res_dir.glob(f"values*/{name}"):
            try:
                tree = ET.parse(vf)
                root = tree.getroot()
            except ET.ParseError:
                continue
            changed = False
            for elem in root.iter():
                if elem.tag in ("string", "item") and elem.text and "'" in elem.text:
                    txt = elem.text
                    # Skip already double-quoted Android string resources
                    stripped = txt.strip()
                    if stripped.startswith('"') and stripped.endswith('"'):
                        continue
                    new_txt = unescaped_apos.sub(r"\'", txt)
                    if new_txt != txt:
                        elem.text = new_txt
                        changed = True
            if changed:
                tree.write(vf, encoding="utf-8", xml_declaration=True)
                fixed_files += 1
    # Also fix JADX `<color name="...">0</color>` -> `#00000000` in values*/colors.xml
    for vf in res_dir.glob("values*/colors.xml"):
        try:
            tree = ET.parse(vf)
            root = tree.getroot()
        except ET.ParseError:
            continue
        changed = False
        for elem in root.iter("color"):
            if elem.text and elem.text.strip() == "0":
                elem.text = "#00000000"
                changed = True
        if changed:
            tree.write(vf, encoding="utf-8", xml_declaration=True)
            fixed_files += 1
    return fixed_files


def _prune_library_resources(res_dir: Path, keep_names: set[str] | None = None) -> int:
    """Remove duplicate/unneeded aapt2 resource entries commonly left by JADX export.

    For example, JADX exports values/public.xml and abc_* / m3_* library resource copies
    that collide once real Maven AAR dependencies (e.g. androidx.appcompat) are injected.
    """
    if not res_dir.is_dir():
        return 0
    removed = 0
    # Applications can own material_* names too. Do not drop this prefix.
    # Remove values/public.xml (JADX resource ID map; collides with aapt2)
    public_xml = res_dir / "values/public.xml"
    if public_xml.is_file():
        public_xml.unlink()
        removed += 1

    # Remove duplicate watch-v<20 directories that collide with AGP's implicit watch-v20 qualifier
    for d in list(res_dir.iterdir()):
        if d.is_dir():
            mw = re.match(r"^(.+-watch)-v(\d+)$", d.name)
            if mw and int(mw.group(2)) < 20 and (res_dir / mw.group(1)).is_dir():
                shutil.rmtree(d)
                removed += 1

    # Remove library-prefixed resource files (abc_*, m3_*, mtrl_*, notification_*, etc.)
    lib_prefixes = (
        "abc_",
        "m3_",
        "mtrl_",
        "design_",
        "tooltip_",
        "notification_template_",
        "notification_action_",
        "compat_",
        "androidx_",
        "ic_call_answer",
        "ic_call_decline",
        "ic_clock_black_",
        "ic_keyboard_black_",
        "ic_m3_",
        "ic_mtrl_",
        "avd_show_password",
        "avd_hide_password",
        "_avd_show_password",
        "_avd_hide_password",

    )
    for path in list(res_dir.rglob("*.xml")) + list(res_dir.rglob("*.png")):
        if path.parent.name.startswith("values"):
            continue
        if path.name.startswith(lib_prefixes) and path.stem not in (keep_names or ()):
            path.unlink(missing_ok=True)
            removed += 1

    # Prune library entries inside values/*.xml (abc_*, Base.*, Widget.AppCompat.*, etc.)
    lib_attr_prefixes = (
        "abc_",
        "m3_",
        "mtrl_",
        "design_",
        "compat_",
        "androidx_",
        "Base.",
        "Platform.",
        "RtlOverlay.",
        "TextAppearance.AppCompat",
        "TextAppearance.Compat",
        "TextAppearance.Material.",
        "TextAppearance.MaterialComponents",
        "TextAppearance.Material3",
        "Theme.AppCompat",
        "Theme.Material.",
        "Theme.MaterialComponents",
        "Theme.Material3",
        "ThemeOverlay.AppCompat",
        "ThemeOverlay.Material.",
        "ThemeOverlay.MaterialComponents",
        "ThemeOverlay.Material3",
        "Widget.AppCompat",
        "Widget.Compat",
        "Widget.Material.",
        "Widget.MaterialComponents",
        "Widget.Material3",
        "Widget.Support",
        "Animation.AppCompat",
        "AlertDialog.AppCompat",
        "status_bar_notification",
        "call_notification_",
        "search_menu_title",
    )
    for val_file in list(res_dir.glob("values*/*.xml")):
        try:
            tree = ET.parse(val_file)
            root = tree.getroot()
        except ET.ParseError:
            continue
        if root.tag != "resources":
            continue
        changed = False
        for child in list(root):
            name = child.attrib.get("name", "")
            if name in (keep_names or ()):
                continue
            # Only prune known library-prefixed resources; preserve app-owned <attr> definitions!
            if (
                name.startswith(lib_attr_prefixes)
                or (child.tag == "declare-styleable" and name.startswith(lib_attr_prefixes))
                or (child.tag == "item" and child.attrib.get("type") == "id" and name.startswith(lib_attr_prefixes))
            ):
                root.remove(child)
                changed = True
                removed += 1
        if changed:
            if len(root) == 0:
                val_file.unlink()
            else:
                tree.write(val_file, encoding="utf-8", xml_declaration=True)
    return removed


def _attribute_conflicts(output: str) -> set[str]:
    """AGP can report the same AAR conflict through either of two XML paths."""
    names = set()
    for line in output.splitlines():
        match = re.search(r"Duplicate value for resource 'attr/([\w.]+)' with config 'DEFAULT'", line)
        if not match:
            continue
        transformed = "/transformed/" in line and "/res/values/" in line
        merged = "/mergeDebugResources/merged.dir/values/values.xml" in line and ".app-mergeDebugResources-" in line
        if transformed or merged:
            names.add(match[1])
    return names


def _deduplicate_aar_values(res_dir: Path, build_output: str) -> int:
    """Remove default attr definitions, preserving references, qualifiers and unrelated values."""
    names = _attribute_conflicts(build_output)
    if not names:
        return 0
    changed = 0
    for path in sorted(res_dir.glob("values/*.xml")):
        try:
            tree = ET.parse(path)
        except ET.ParseError:
            continue
        root = tree.getroot()
        if root.tag != "resources":
            continue
        before = changed
        for elem in list(root):
            if elem.tag == "declare-styleable":
                for attr in elem.findall("attr"):
                    name = attr.get("name")
                    if name in names and (len(attr) or "format" in attr.attrib):
                        # Keep R.styleable indexes even when the AAR supplies the definition.
                        attr.clear()
                        attr.set("name", name)
                        changed += 1
            elif (elem.tag == "attr" or (elem.tag == "item" and elem.get("type") == "attr")) and elem.get("name") in names:
                root.remove(elem)
                changed += 1
        if changed > before:
            if len(root):
                tree.write(path, encoding="utf-8", xml_declaration=True)
            else:
                path.unlink()
    return changed


def stabilize_project(
    raw_dir: Path,
    decoded_dir: Path,
    apk_path: Path,
    work_dir: Path,
    toolchain: Toolchain,
    reference_wrapper_dir: Path | None = None,
    run_builds: bool = True,
) -> StabilizationReport:
    """Copy raw_dir -> work_dir and apply deterministic Stages 1 & 2 (Condition B)."""
    if work_dir.exists():
        shutil.rmtree(work_dir)
    shutil.copytree(raw_dir, work_dir)
    actions: list[str] = ["copied raw/ to deterministic work_dir"]

    manifest_path = work_dir / "app/src/main/AndroidManifest.xml"
    app_package = parse_manifest_package(manifest_path)
    if not app_package:
        app_package = parse_manifest_package(decoded_dir / "AndroidManifest.xml")
    if not re.fullmatch(r"[a-zA-Z_]\w*(?:\.[a-zA-Z_]\w*)+", app_package):
        raise ValueError("Missing or invalid Android package name")

    installed_max_sdk = detect_installed_max_sdk(toolchain)
    min_sdk, target_sdk, compile_sdk = parse_apktool_sdk_info(decoded_dir, installed_max_sdk)
    actions.append(f"detected package={app_package}, sdk=({min_sdk}/{target_sdk}/{compile_sdk})")

    if target_sdk > compile_sdk:
        actions.append(f"target SDK {target_sdk} exceeds installed compile SDK {compile_sdk}")
    # Stabilize Gradle build files & wrapper
    _write_stabilized_gradle_files(work_dir, app_package, compile_sdk, min_sdk, target_sdk)
    raw_manifest = ET.parse(manifest_path).getroot()
    android = "{http://schemas.android.com/apk/res/android}"
    version = raw_manifest.get(android + "versionCode", "1")
    label = raw_manifest.get(android + "versionName", "1.0")
    if version.isdecimal() and re.fullmatch(r"[A-Za-z0-9._+ -]+", label):
        gradle = work_dir / "app/build.gradle"
        gradle.write_text(gradle.read_text().replace("versionCode 1\n", f"versionCode {version}\n")
                          .replace('versionName "1.0"', f'versionName "{label}"'))
    actions.append("wrote AGP 8.7.3 stabilized Gradle files")

    if _sync_gradle_wrapper(work_dir, reference_wrapper_dir):
        actions.append("synced Gradle 8.10.2 wrapper")
    ensure_local_properties(work_dir, toolchain)

    # Raise the diagnostic ceiling to expose progress on large projects.
    with (work_dir / "app/build.gradle").open("a") as stream:
        stream.write("\ntasks.withType(JavaCompile).configureEach { options.compilerArgs += ['-Xmaxerrs', '2000'] }\n")
    # Clean manifest package= attribute for AGP 8+
    if _clean_manifest_package_attr(manifest_path):
        actions.append("cleaned package/compileSdkVersion attrs from AndroidManifest.xml")

    # Stage 1: Third-party library pruning + Maven injection
    prune_report = prune_third_party_libraries(work_dir, apk_path, app_package)
    actions.append(
        f"pruned {len(prune_report.pruned_directories)} library trees "
        f"({prune_report.files_before} -> {prune_report.files_after} Java files), "
        f"injected {len(prune_report.injected_coordinates)} Maven coords"
    )

    # Rule 7: Prune decompiled D8 coreLibraryDesugaring j$/ tree & restore java.* APIs
    j_pruned, j_rewritten = _restore_desugared_jdk_libs(work_dir / "app/src/main/java")
    if j_pruned:
        actions.append(f"pruned {j_pruned} D8 desugar_jdk_libs (j$/) files and rewrote {j_rewritten} app files (Rule 7)")

    # D8 emits throwing NoClassDefFoundError / /* synthetic */ stubs for newer Android framework classes.
    android_stubs_dir = work_dir / "app/src/main/java/android"
    if compile_sdk >= 34 and android_stubs_dir.is_dir():
        stub_count = 0
        for stub in list(android_stubs_dir.rglob("*.java")):
            rel_parts = stub.relative_to(android_stubs_dir).parts
            if rel_parts and rel_parts[0] == "support":
                continue
            txt = stub.read_text(encoding="utf-8", errors="replace")
            if "throw new NoClassDefFoundError();" in txt or "/* synthetic */" in txt:
                stub.unlink()
                stub_count += 1
        if stub_count:
            actions.append(f"removed {stub_count} D8 android.* framework stubs")

    # Retained libraries can have the same JADX getter aliases as app code.
    for path in (work_dir / "app/src/main/java").rglob("*.java"):
        original = path.read_text()
        updated = re.sub(r"(renamed from: (component[0-9]+), reason: from getter \*/\s+public final [^\n(]+? )get\w+(?=\(\))",
                         r"\1\2", original)
        if "import org.simpleframework.xml.strategy.Name;" in updated and "Name.MARK" in updated:
            updated = updated.replace("Name.MARK", '"id"').replace("import org.simpleframework.xml.strategy.Name;", "")
        if " $VALUES = $values();" in updated:
            rel = path.relative_to(work_dir / "app/src/main/java").with_suffix(".smali")
            for smali_file in decoded_dir.glob(f"smali*/{rel}"):
                try:
                    updated = restore_enum(updated, path.stem, smali_file.read_text())
                except ValueError as error:
                    actions.append(f"left uncertain enum unchanged: {error}")
        if updated != original:
            path.write_text(updated)
            actions.append(f"restored decompiled names in {path.name}")

    # Rule 9: Rewrite JADX `this.f$0` (member access or bare arg) inside `$$ExternalSyntheticLambda`
    f0_files, f0_fixes = _fix_jadx_synthetic_lambda_f0(work_dir / "app/src/main/java")
    if f0_fixes:
        actions.append(f"fixed {f0_fixes} JADX synthetic this.f$0 lambda refs across {f0_files} files (Rule 9)")

    # Rule 12: Remove dead `AnonymousClassN anonymousClassM = AnonymousClassN.this;` lines
    anon_files, anon_fixes = _remove_dead_anonymous_class_self_refs(work_dir / "app/src/main/java")
    if anon_fixes:
        actions.append(f"removed {anon_fixes} dead AnonymousClass self-refs across {anon_files} files (Rule 12)")

    # Rule 13: Remove bogus JADX `{ super(...); }` / `super(...);` inside anonymous subclasses
    sup_files, sup_fixes = _remove_bogus_anonymous_super_calls(work_dir / "app/src/main/java")
    if sup_fixes:
        actions.append(f"removed {sup_fixes} bogus JADX anonymous super() calls across {sup_files} files (Rule 13)")

    # Rule 14: Rewrite Kotlin 1.9 synthetic `$default` stdlib calls to public overloads
    kt_files, kt_fixes = _rewrite_kotlin_synthetic_defaults(work_dir / "app/src/main/java")
    if kt_fixes:
        actions.append(f"rewrote {kt_fixes} Kotlin synthetic $default calls across {kt_files} files (Rule 14)")

    # Java-only libraries cannot provide Android styleables.
    if not any(c.startswith(("androidx.", "com.google.android.material:"))
               for c in prune_report.injected_coordinates):
        styleables_restored = _restore_declare_styleables_from_r_java(
            work_dir / "app/src/main/java", work_dir / "app/src/main/res", app_package
        )
        if styleables_restored:
            actions.append(f"reconstructed {styleables_restored} <declare-styleable> blocks from R.java (Rule 8)")

    # Auto-inject androidx.databinding:viewbinding if decompiled sources reference androidx.viewbinding
    java_root_dir = work_dir / "app/src/main/java"
    if java_root_dir.is_dir() and any(
        "androidx.viewbinding." in jf.read_text(encoding="utf-8", errors="replace")
        for jf in java_root_dir.rglob("*.java")
    ):
        gpath = work_dir / "app/build.gradle"
        gtxt = gpath.read_text(encoding="utf-8")
        if "androidx.databinding:viewbinding" not in gtxt:
            gtxt = gtxt.replace(
                "dependencies {\n",
                "dependencies {\n    implementation 'androidx.databinding:viewbinding:8.7.3'\n",
                1,
            )
            gpath.write_text(gtxt, encoding="utf-8")
            actions.append("injected androidx.databinding:viewbinding:8.7.3")

    from redexter.stages.recovery import restore_payload, recover_ids, repair_locals
    actions.extend(restore_payload(work_dir, decoded_dir))
    actions.extend(repair_locals(java_root_dir))
    known_ids = recover_ids(java_root_dir, work_dir / "app/src/main/res", app_package, decoded_dir)
    actions.append(f"recovered {known_ids} programmatic resource IDs")

    # Rule 10: Preserve custom BuildConfig fields before removing decompiled BuildConfig.java
    bc_fields = _preserve_custom_buildconfig_fields(
        work_dir / "app/src/main/java", app_package, work_dir / "app/build.gradle"
    )
    if bc_fields:
        actions.append(f"preserved {bc_fields} custom BuildConfig field(s) in app/build.gradle (Rule 10)")

    # Remove decompiled R.java & BuildConfig.java
    removed_r = _remove_decompiled_r_and_buildconfig(work_dir / "app/src/main/java", app_package)
    if removed_r:
        actions.append(f"removed {len(removed_r)} decompiled R/BuildConfig files")

    # Rule 6: Sync cleanly decoded values*/styles.xml from apktool BEFORE pruning library styles
    styles_synced = _sync_styles_from_apktool(work_dir / "app/src/main/res", decoded_dir / "res")
    if styles_synced:
        actions.append(f"synced {styles_synced} decoded values*/styles.xml from apktool (Rule 6)")

    # Rule 11: Escape unescaped apostrophes in values*/strings.xml and plurals.xml
    apos_fixed = _sanitize_values_apostrophes(work_dir / "app/src/main/res")
    if apos_fixed:
        actions.append(f"escaped unescaped apostrophes in {apos_fixed} values XML files (Rule 11)")

    # Prune library resources ONLY when AndroidX / Material AARs were actually injected
    has_ui_aar = any(
        c.startswith(("androidx.", "com.google.android.material:"))
        for c in prune_report.injected_coordinates
    )
    if has_ui_aar:
        res_removed = _prune_library_resources(work_dir / "app/src/main/res")
        actions.append(f"pruned {res_removed} colliding library resource files/entries")
    else:
        # Still remove JADX values/public.xml and colliding watch-v<20 dirs
        pub = work_dir / "app/src/main/res/values/public.xml"
        if pub.is_file():
            pub.unlink()
            actions.append("removed values/public.xml")

    # Rule 2: Restore decoded .9.png nine-patch files from apktool
    nine_restored = _restore_nine_patch_from_apktool(work_dir / "app/src/main/res", decoded_dir / "res")
    if nine_restored:
        actions.append(f"restored {nine_restored} decoded .9.png nine-patch drawables from apktool")

    # Rule 4: Sanitize JADX comma-formatted floats in vector XMLs
    floats_fixed = _sanitize_jadx_xml_floats(work_dir / "app/src/main/res")
    if floats_fixed:
        actions.append(f"sanitized {floats_fixed} comma-formatted XML float attributes")

    report = StabilizationReport(
        work_dir=work_dir,
        app_package=app_package,
        compile_sdk=compile_sdk,
        min_sdk=min_sdk,
        target_sdk=target_sdk,
        actions=actions,
        prune_report=prune_report,
    )

    if run_builds:
        build_stabilized(report, toolchain)
    return report


def build_stabilized(report: StabilizationReport, toolchain: Toolchain, *, resources_only=False):
    work_dir, actions = report.work_dir, report.actions
    logs_dir = work_dir.parent / "logs_deterministic"
    report.resource_build = run_gradle_task(
        work_dir, ":app:processDebugResources", toolchain, logs_dir / "01_resources.log"
    )
    # AAR metadata for very new libraries can require a newer plugin than
    # the exported wrapper supports. Retry once with bounded compatible versions.
    failure = report.resource_build.combined_output
    if not report.resource_build.ok and re.search(
        r"requires Android Gradle plugin|requires libraries and applications|requires .*compileSdk", failure
    ):
        gradle = work_dir / "app/build.gradle"
        original = gradle.read_text()
        pins = ("androidx.appcompat:appcompat:1.7.0", "androidx.fragment:fragment:1.8.5",
                "androidx.fragment:fragment-ktx:1.8.5", "com.google.android.material:material:1.12.0",
                "androidx.lifecycle:lifecycle-runtime:2.8.7", "androidx.lifecycle:lifecycle-viewmodel:2.8.7")
        extra = "".join(f"        force '{pin}'\n" for pin in pins)
        gradle.write_text(original.replace("resolutionStrategy {\n", "resolutionStrategy {\n" + extra))
        retry_build = run_gradle_task(work_dir, ":app:processDebugResources", toolchain,
                                      logs_dir / "01_metadata.log")
        if retry_build.ok or "Duplicate value for resource" in retry_build.combined_output:
            actions.append("AAR compatibility retry with " + ", ".join(pins))
            report.resource_build = retry_build
        else:
            gradle.write_text(original)
            actions.append("reverted unsuccessful AAR compatibility retry")
    # AAPT may surface previously hidden conflicts in successive batches.
    seen = set()
    for retry in range(1, 21):
        result = report.resource_build
        if result.ok or result.exit_code == 124:
            break
        conflicts = frozenset(_attribute_conflicts(result.combined_output))
        if not conflicts:
            break
        if conflicts in seen:
            actions.append("resource retry stopped: repeated conflict set")
            break
        seen.add(conflicts)
        deduped = _deduplicate_aar_values(work_dir / "app/src/main/res", result.combined_output)
        if not deduped:
            actions.append("resource retry stopped: no matching local definitions")
            break
        actions.append(dict(rule="resource_conflicts", retry=retry, names=sorted(conflicts), changed=deduped))
        report.resource_build = run_gradle_task(
            work_dir, ":app:processDebugResources", toolchain, logs_dir / f"01_retry{retry}.log"
        )
    else:
        if not report.resource_build.ok:
            actions.append("resource retry limit reached")
    if report.resource_build.ok and not resources_only:
        report.javac_build = run_gradle_task(
            work_dir, ":app:compileDebugJavaWithJavac", toolchain, logs_dir / "02_javac.log"
        )
        if report.javac_build.ok:
            report.assemble_build = run_gradle_task(
                work_dir, ":app:assembleDebug", toolchain, logs_dir / "03_assemble.log"
            )

    return report
