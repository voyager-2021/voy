"""One generic node type: `kind` says what it is, the fields are attributes."""


class Node:
    def __init__(self, kind, token, **fields):
        self.kind, self.line, self.col = kind, token.line, token.col
        self.fields = tuple(fields)
        self.__dict__.update(fields)


def dump(value, depth=0):
    pad = "  " * depth
    if isinstance(value, Node):
        out = f"{value.kind}"
        for name in value.fields:
            child = getattr(value, name)
            if child is None or child == []:
                continue
            out += f"\n{pad}  {name}: {dump(child, depth + 1)}"
        return out
    if isinstance(value, list):
        return "".join(f"\n{pad}  - {dump(v, depth + 1)}" for v in value)
    return repr(value)
