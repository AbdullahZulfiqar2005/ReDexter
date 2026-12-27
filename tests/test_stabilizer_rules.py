"""Unit tests for universal deterministic stabilizer rules (Rules 9, 12, 13, 14)."""

from __future__ import annotations

from pathlib import Path

from redexter.stages.stabilizer import (
    _fix_jadx_synthetic_lambda_f0,
    _remove_bogus_anonymous_super_calls,
    _remove_dead_anonymous_class_self_refs,
    _rewrite_kotlin_synthetic_defaults,
)


def test_rule9_fixes_member_and_bare_this_f0(tmp_path: Path) -> None:
    jf = tmp_path / "com/example/MainActivity.java"
    jf.parent.mkdir(parents=True)
    jf.write_text(
        "package com.example;\n"
        "public class MainActivity {\n"
        "    void setup() {\n"
        "        // from class: com.example.MainActivity$$ExternalSyntheticLambda0\n"
        "        new Runnable() {\n"
        "            public void run() {\n"
        "                this.f$0.onClick();\n"
        "                MainActivity.lambda$0(this.f$0, 42);\n"
        "            }\n"
        "        };\n"
        "    }\n"
        "}\n",
        encoding="utf-8",
    )
    files, fixes = _fix_jadx_synthetic_lambda_f0(tmp_path)
    assert files == 1
    assert fixes == 2
    out = jf.read_text(encoding="utf-8")
    assert "MainActivity.this.onClick();" in out
    assert "MainActivity.lambda$0(MainActivity.this, 42);" in out


def test_rule12_removes_only_dead_anonymous_self_refs(tmp_path: Path) -> None:
    jf = tmp_path / "com/example/Widget.java"
    jf.parent.mkdir(parents=True)
    jf.write_text(
        "package com.example;\n"
        "public class Widget {\n"
        "    void run() {\n"
        "        AnonymousClass1 anonymousClass1 = AnonymousClass1.this;\n"
        "        AnonymousClass2 anonymousClass2 = AnonymousClass2.this;\n"
        "        anonymousClass2.doWork();\n"
        "    }\n"
        "}\n",
        encoding="utf-8",
    )
    files, removed = _remove_dead_anonymous_class_self_refs(tmp_path)
    assert files == 1
    assert removed == 1
    out = jf.read_text(encoding="utf-8")
    assert "anonymousClass1" not in out
    assert "AnonymousClass2 anonymousClass2 = AnonymousClass2.this;" in out


def test_rule13_removes_bogus_anonymous_super_calls_only(tmp_path: Path) -> None:
    jf = tmp_path / "com/example/Demo.java"
    jf.parent.mkdir(parents=True)
    jf.write_text(
        "package com.example;\n"
        "public class Demo extends Object {\n"
        "    Demo() {\n"
        "        super();\n"
        "    }\n"
        "    Object a = new Object() {\n"
        "        /* JADX WARN: 'super' call moved to the top of the method (can break code semantics) */\n"
        "        {\n"
        "            super();\n"
        "        }\n"
        "    };\n"
        "    Object b = new Object() {\n"
        "        /* JADX WARN: 'super' call moved to the top of the method */\n"
        "        super(1);\n"
        "    };\n"
        "}\n",
        encoding="utf-8",
    )
    files, removed = _remove_bogus_anonymous_super_calls(tmp_path)
    assert files == 1
    assert removed == 2
    out = jf.read_text(encoding="utf-8")
    assert "    Demo() {\n        super();\n    }" in out
    assert "super(1);" not in out


def test_rule14_rewrites_kotlin_synthetic_defaults(tmp_path: Path) -> None:
    jf = tmp_path / "com/example/KtCaller.java"
    jf.parent.mkdir(parents=True)
    jf.write_text(
        "package com.example;\n"
        "import kotlin.text.StringsKt;\n"
        "import kotlin.collections.CollectionsKt;\n"
        "public class KtCaller {\n"
        "    void f(String s, java.util.List<String> xs) {\n"
        "        StringsKt.split$default((CharSequence) s, new String[]{\",\"}, false, 0, 6, (Object) null);\n"
        "        StringsKt.contains$default((CharSequence) s, (CharSequence) \"a\", false, 2, (Object) null);\n"
        "        StringsKt.replace$default(s, \"a\", \"b\", false, 4, (Object) null);\n"
        "        CollectionsKt.joinToString$default(xs, \", \", null, null, 0, null, null, 62, null);\n"
        "    }\n"
        "}\n",
        encoding="utf-8",
    )
    files, rewrites = _rewrite_kotlin_synthetic_defaults(tmp_path)
    assert files == 1
    assert rewrites == 4
    out = jf.read_text(encoding="utf-8")
    assert "$default(" not in out
    assert 'StringsKt.split((CharSequence) s, new String[]{","}, false, 0);' in out
    assert 'StringsKt.contains((CharSequence) s, (CharSequence) "a", false);' in out
    assert 'StringsKt.replace(s, "a", "b", false);' in out
    assert 'CollectionsKt.joinToString(xs, ", ", "", "", -1, "...", null);' in out
