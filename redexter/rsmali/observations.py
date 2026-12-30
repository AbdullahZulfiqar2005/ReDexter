"""Bounded Python oracle for the owned Counter and Score examples only.

Deliberately independent of the compiler's parser, opcode definitions and view.
This observes a small fixture language, not Android execution.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import re

from .model import Invalid
from .project import _file


def _i32(value):
    return (value + 2147483648) % 4294967296 - 2147483648


def _code(source, signature):
    lines = [line.partition("#")[0].strip() for line in source.decode().split("\n")]
    starts = [i for i, line in enumerate(lines)
              if line.startswith(".method ") and line.split()[-1] == signature]
    if len(starts) != 1:
        raise Invalid(f"expected one fixture method {signature}")
    start = starts[0]
    try:
        end = lines.index(".end method", start)
    except ValueError as exc:
        raise Invalid("missing fixture method end") from exc
    code, targets = [], {}
    for line in lines[start + 1:end]:
        if not line or line.startswith((".locals ", ".registers ", ".line ")):
            continue
        if line.startswith(":"):
            if line in targets:
                raise Invalid("duplicate fixture label")
            targets[line] = len(code)
            continue
        code.append(tuple(line.replace(",", " ").split()))
    return "static" in lines[start].split(), code, targets


def evaluate(source: bytes, signature: str, args: tuple[int, ...], limit=2048):
    if not re.fullmatch(r"[A-Za-z]+\(I*\)I", signature):
        raise Invalid("only fixture integer signatures are supported")
    if len(args) != signature.split("(")[1].index(")"):
        raise Invalid("wrong fixture argument count")
    static, code, targets = _code(source, signature)
    regs = {f"p{i + int(not static)}": _i32(value) for i, value in enumerate(args)}
    pc = 0
    for _ in range(limit):
        if not 0 <= pc < len(code):
            raise Invalid("fixture fell through")
        step = code[pc]
        pc += 1
        try:
            match step:
                case ("return", reg):
                    return regs[reg]
                case ("const/4", dest, literal):
                    regs[dest] = _i32(int(literal, 0))
                case ("move", dest, src):
                    regs[dest] = regs[src]
                case ("add-int/lit8", dest, src, literal):
                    regs[dest] = _i32(regs[src] + int(literal, 0))
                case ("mul-int/lit8", dest, src, literal):
                    regs[dest] = _i32(regs[src] * int(literal, 0))
                case ("add-int", dest, left, right):
                    regs[dest] = _i32(regs[left] + regs[right])
                case ("sub-int", dest, left, right):
                    regs[dest] = _i32(regs[left] - regs[right])
                case ("if-le", left, right, target):
                    if regs[left] <= regs[right]:
                        pc = targets[target]
                case ("if-lez", reg, target):
                    if regs[reg] <= 0:
                        pc = targets[target]
                case ("goto", target):
                    pc = targets[target]
                case _:
                    raise Invalid(f"unsupported fixture instruction {step[0]}")
        except (KeyError, ValueError) as exc:
            raise Invalid(f"cannot evaluate {signature} at instruction {pc}: {exc}") from exc
    raise Invalid(f"{signature} exceeded {limit} fixture steps")


@dataclass(frozen=True)
class Case:
    name: str
    signature: str
    args: tuple[int, ...]
    control: int
    edited: int


CASES = (
    Case("Counter", "next(I)I", (0,), 1, 2),
    Case("Counter", "next(I)I", (1,), 2, 3),
    Case("Counter", "next(I)I", (2147483647,), -2147483648, -2147483647),
    Case("Counter", "calculate(II)I", (9, 4), 13, 5),
    Case("Counter", "calculate(II)I", (-3, -7), -10, 4),
    Case("Counter", "calculate(II)I", (-2147483648, 1), -2147483647, 2147483647),
    Case("Counter", "distance(II)I", (-3, 9), 12, 12),
    Case("Counter", "distance(II)I", (9, -3), 12, 12),
    Case("Counter", "distance(II)I", (5, 5), 0, 0),
    Case("Counter", "reset()I", (), 0, 0),
    Case("Score", "twice(I)I", (-11,), -22, -22),
    Case("Score", "twice(I)I", (1073741824,), -2147483648, -2147483648),
    Case("Score", "sumDown(I)I", (-1,), 0, 0),
    Case("Score", "sumDown(I)I", (0,), 0, 0),
    Case("Score", "sumDown(I)I", (5,), 15, 15),
    Case("Score", "sumDown(I)I", (100,), 5050, 5050),
)


def observe(root: Path):
    if root.is_symlink():
        raise Invalid("unexpected experiment symlink")
    observations = []
    for variant in ("control", "edited"):
        sources = {name: _file(root, f"{variant}/{name}.smali").read_bytes()
                   for name in ("Counter", "Score")}
        for case in CASES:
            expected = getattr(case, variant)
            actual = evaluate(sources[case.name], case.signature, case.args)
            observations.append({"variant": variant, "class": case.name,
                                 "method": case.signature, "args": list(case.args),
                                 "expected": expected, "observed": actual,
                                 "passed": expected == actual})
        count = 0
        for tap, expected in enumerate((1, 2) if variant == "control" else (2, 4), 1):
            count = evaluate(sources["Counter"], "next(I)I", (count,))
            observations.append({"variant": variant, "class": "Counter", "tap": tap,
                                 "expected": expected, "observed": count,
                                 "passed": count == expected})
    return {"engine": "bounded_python_fixture", "device": "not_run", "assembly": "not_run",
            "passed": all(row["passed"] for row in observations), "checks": observations}
