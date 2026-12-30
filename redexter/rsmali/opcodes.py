"""Encoding constraints for the integer subset. Widths count 16-bit code units."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Form:
    shape: str
    width: int
    registers: tuple[int, ...] = ()
    literal_bits: int = 0
    branch_bits: int = 0
    writes: bool = False
    reads_dest: bool = False


BINARY = {"add-int": "+", "sub-int": "-", "mul-int": "*",
          "and-int": "&", "or-int": "|", "xor-int": "^"}
TWO_ADDR = {op + "/2addr": symbol for op, symbol in BINARY.items()}
LITERALS = {op + "/lit8": symbol for op, symbol in BINARY.items() if op != "sub-int"}
LARGE = {op + "/lit16": symbol for op, symbol in BINARY.items() if op != "sub-int"}
UNARY = {"neg-int": "-", "not-int": "~"}
CONDITIONS = {"if-eq": "==", "if-ne": "!=", "if-lt": "<",
              "if-le": "<=", "if-gt": ">", "if-ge": ">="}
CONSTANTS = {"const/4": 4, "const/16": 16, "const": 32}
MOVES = {"move": Form("rr", 1, (4, 4), writes=True),
         "move/from16": Form("rr", 2, (8, 16), writes=True),
         "move/16": Form("rr", 3, (16, 16), writes=True)}
JUMPS = {"goto": Form("t", 1, branch_bits=8),
         "goto/16": Form("t", 2, branch_bits=16),
         "goto/32": Form("t", 3, branch_bits=32)}
FORMS = {
    **MOVES, **JUMPS,
    "return": Form("r", 1, (8,)),
    "const/4": Form("rn", 1, (4,), 4, writes=True),
    "const/16": Form("rn", 2, (8,), 16, writes=True),
    "const": Form("rn", 3, (8,), 32, writes=True),
    **dict.fromkeys(BINARY, Form("rrr", 2, (8, 8, 8), writes=True)),
    **dict.fromkeys(TWO_ADDR, Form("rr", 1, (4, 4), writes=True, reads_dest=True)),
    **dict.fromkeys(UNARY, Form("rr", 1, (4, 4), writes=True)),
    **dict.fromkeys(LITERALS, Form("rrn", 2, (8, 8), 8, writes=True)),
    **dict.fromkeys(LARGE, Form("rrn", 2, (4, 4), 16, writes=True)),
    **dict.fromkeys(CONDITIONS, Form("rrt", 2, (4, 4), branch_bits=16)),
    **{op + "z": Form("rt", 2, (8,), branch_bits=16) for op in CONDITIONS},
}
SHAPES = {op: form.shape for op, form in FORMS.items()}
