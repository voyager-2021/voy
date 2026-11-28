"""#if / #elif / #else / #endif. Removed lines become blank so line numbers hold."""
import re

from .errors import VoyError

DIRECTIVE = re.compile(r"\s*#\s*(\w*)\s*(.*?)\s*(?://.*)?$")
CONDITION = re.compile(r"(not\s+)?([A-Za-z_]\w*)$")


def preprocess(source, flags=()):
    out = []
    stack = []  # [parent_active, branch_taken, active, seen_else, line]
    for n, line in enumerate(source.split("\n"), 1):
        line = line.rstrip("\r")
        active = stack[-1][2] if stack else True
        if not line.lstrip().startswith("#"):
            out.append(line if active else "")
            continue
        name, arg = DIRECTIVE.match(line).groups()
        out.append("")

        def condition():
            m = CONDITION.match(arg)
            if not m:
                raise VoyError(f"#{name} needs a flag or 'not FLAG'", n, 1)
            return (m[2] in flags) != bool(m[1])

        if name == "if":
            value = condition()
            stack.append([active, value, active and value, False, n])
            continue
        if name not in ("elif", "else", "endif"):
            raise VoyError(f"unknown directive #{name}", n, 1)
        if not stack:
            raise VoyError(f"#{name} without #if", n, 1)
        top = stack[-1]
        if name != "elif" and arg:
            raise VoyError(f"#{name} takes no condition", n, 1)
        if name == "endif":
            stack.pop()
            continue
        if top[3]:
            raise VoyError(f"#{name} after #else", n, 1)
        value = condition() if name == "elif" else True
        top[2] = top[0] and not top[1] and value
        top[1] = top[1] or value
        top[3] = name == "else"
    if stack:
        raise VoyError("#if without #endif", stack[-1][4], 1)
    return "\n".join(out)
