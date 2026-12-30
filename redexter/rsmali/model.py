"""Source spans are absolute byte offsets, end exclusive. Lines are one-based."""
from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256


class Invalid(ValueError):
    """Invalid source, unsupported edit or inconsistent project."""


def digest(data: bytes) -> str:
    return sha256(data).hexdigest()


@dataclass(frozen=True)
class Span:
    start: int
    end: int
    line: int


@dataclass(frozen=True)
class Instruction:
    op: str
    args: tuple[str, ...]
    span: Span
    operands: tuple[Span, ...]


@dataclass(frozen=True)
class Method:
    identity: str
    span: Span
    code: tuple[Instruction, ...] = ()
    flags: tuple[str, ...] = ()
    aliases: tuple[tuple[str, str], ...] = ()
    reason: str = ""


@dataclass(frozen=True)
class Document:
    source: bytes
    owner: str
    methods: tuple[Method, ...]
