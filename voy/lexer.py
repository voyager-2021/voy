import re
from dataclasses import dataclass
from .errors import VoyError

KEYWORDS = {
    "fn", "class", "interface", "struct", "enum", "let", "const", "if", "elif", "else",
    "while", "for", "in", "return", "break", "continue", "pass", "import", "from",
    "nil", "true", "false", "and", "or", "not", "self", "super", "match", "case",
    "try", "except", "finally", "raise", "as",
}

TOKEN_RE = re.compile(r"""
    (?P<WS>[ ]+)
  | (?P<COMMENT>//.*)
  | (?P<FLOAT>[0-9]+(?:\.[0-9]+(?:[eE][+-]?[0-9]+)?|[eE][+-]?[0-9]+))
  | (?P<INT>[0-9]+)
  | (?P<FSTRING>f"(?:\\.|[^"\\])*")
  | (?P<SPECIAL>\$[A-Za-z_]\w*)
  | (?P<NAME>[A-Za-z_]\w*)
  | (?P<STRING>"(?:\\.|[^"\\])*")
  | (?P<OP>->|\*\*|==|!=|<=|>=|\+=|-=|\*=|/=|[-+*/%=<>()\[\]{}:,.?@])
""", re.VERBOSE)

@dataclass
class Token:
    kind: str    # INT FLOAT STRING FSTRING NAME SPECIAL KEYWORD OP NEWLINE INDENT DEDENT EOF
    value: str
    line: int
    col: int

def lex(source):
    tokens = []
    indents = [0]
    brackets = []  # open brackets: newlines and indentation are ignored inside
    lines = source.split("\n")

    for lineno, line in enumerate(lines, 1):
        line = line.rstrip("\r")
        pos = 0
        if not brackets:
            stripped = line.lstrip(" \t")
            if not stripped or stripped.startswith("//"):
                continue  # blank/comment lines never change indentation
            width = len(line) - len(stripped)
            if "\t" in line[:width]:
                raise VoyError("tabs are not allowed for indentation", lineno, 1)
            if width > indents[-1]:
                indents.append(width)
                tokens.append(Token("INDENT", "", lineno, 1))
            while width < indents[-1]:
                indents.pop()
                tokens.append(Token("DEDENT", "", lineno, 1))
            if width != indents[-1]:
                raise VoyError("indentation matches no outer block", lineno, width + 1)
            pos = width

        while pos < len(line):
            m = TOKEN_RE.match(line, pos)
            if not m:
                what = "unterminated string" if line[pos] == '"' else f"unexpected character {line[pos]!r}"
                raise VoyError(what, lineno, pos + 1)
            kind, value, col = m.lastgroup, m.group(), pos + 1
            pos = m.end()
            if kind in ("WS", "COMMENT"):
                continue
            if kind == "NAME" and value in KEYWORDS:
                kind = "KEYWORD"
            if kind == "OP":
                if value in "([{":
                    brackets.append((value, lineno, col))
                elif value in ")]}":
                    if not brackets or brackets[-1][0] + value not in ("()", "[]", "{}"):
                        raise VoyError(f"unmatched {value!r}", lineno, col)
                    brackets.pop()
            tokens.append(Token(kind, value, lineno, col))

        if not brackets:
            tokens.append(Token("NEWLINE", "", lineno, len(line) + 1))

    if brackets:
        ch, l, c = brackets[-1]
        raise VoyError(f"{ch!r} was never closed", l, c)
    end = len(lines)
    tokens += [Token("DEDENT", "", end, 1) for _ in indents[1:]]
    tokens.append(Token("EOF", "", end, 1))
    return tokens
