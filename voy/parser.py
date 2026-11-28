"""Recursive-descent parser: tokens -> AST."""
from .ast import Node
from .errors import VoyError
from .lexer import lex
from .preprocessor import preprocess

SPECIALS = {f"${n}" for n in "init add sub mul div mod neg eq lt index str".split()}
COMPARISONS = ("==", "!=", "<", ">", "<=", ">=")
ESCAPES = {"n": "\n", "t": "\t", "r": "\r", '"': '"', "\\": "\\", "0": "\0"}


def parse(source, flags=()):
    return Parser(lex(preprocess(source, flags))).module()


class Parser:
    def __init__(self, tokens):
        self.tokens = tokens
        self.pos = 0
        self.loops = 0
        self.functions = 0

    # ----- token helpers -----
    @property
    def tok(self):
        return self.tokens[self.pos]

    def error(self, msg, tok=None):
        tok = tok or self.tok
        raise VoyError(msg, tok.line, tok.col)

    def advance(self):
        tok = self.tok
        if tok.kind != "EOF":
            self.pos += 1
        return tok

    def at(self, *values):
        return self.tok.kind in ("OP", "KEYWORD") and self.tok.value in values

    def accept(self, *values):
        return self.advance() if self.at(*values) else None

    def found(self):
        return repr(self.tok.value) if self.tok.value else self.tok.kind.lower()

    def expect(self, value):
        if not self.at(value):
            self.error(f"expected {value!r}, found {self.found()}")
        return self.advance()

    def kind(self, kind, what):
        if self.tok.kind != kind:
            self.error(f"expected {what}, found {self.found()}")
        return self.advance()

    def name(self, what="a name"):
        return self.kind("NAME", what).value

    def newline(self):
        self.kind("NEWLINE", "end of line")

    def comma_list(self, close, item):
        """item (',' item)* [','] close"""
        items = []
        while not self.accept(close):
            items.append(item())
            if not self.accept(","):
                self.expect(close)
                break
        return items

    # ----- declarations -----
    def module(self):
        start, body = self.tok, []
        while self.tok.kind != "EOF":
            body.append(self.top_level())
        return Node("Module", start, body=body)

    def top_level(self):
        if self.at("import"):
            tok = self.advance()
            module = self.dotted()
            self.newline()
            return Node("Import", tok, module=module)
        if self.at("from"):
            tok = self.advance()
            module = self.dotted()
            self.expect("import")
            names = [self.name()]
            while self.accept(","):
                names.append(self.name())
            self.newline()
            return Node("FromImport", tok, module=module, names=names)
        if self.at("const"):
            return self.variable()
        if self.at("fn"):
            return self.function()
        if self.at("class", "interface", "struct"):
            return self.type_decl()
        if self.at("enum"):
            return self.enum()
        if self.at("@"):
            return self.extern()
        self.error("only declarations, imports and const are allowed at top level")

    def dotted(self):
        parts = [self.name("a module name")]
        while self.accept("."):
            parts.append(self.name())
        return ".".join(parts)

    def extern(self):
        tok = self.expect("@")
        if self.name("'extern'") != "extern":
            self.error("the only decorator is @extern", tok)
        self.expect("(")
        args = self.comma_list(")", lambda: self.string(self.kind("STRING", "a string")))
        if len(args) != 2 or args[0] != "c":
            self.error('expected @extern("c", "library")', tok)
        self.newline()
        fn = self.function(body=False)
        return Node("Extern", tok, library=args[1], function=fn)

    def function(self, method=False, body=True):
        tok = self.expect("fn")
        if self.tok.kind == "SPECIAL":
            if not method:
                self.error("special methods only belong inside a type")
            if self.tok.value not in SPECIALS:
                self.error(f"unknown special method {self.tok.value}")
            name = self.advance().value
        else:
            name = self.name("a function name")
        params = self.params()
        returns = self.type() if self.accept("->") else None
        if not body:
            self.newline()
            return Node("Function", tok, name=name, params=params, returns=returns, body=None)
        return Node("Function", tok, name=name, params=params, returns=returns,
                    body=self.function_body())

    def function_body(self):
        loops, self.loops = self.loops, 0  # break can't cross a function boundary
        self.functions += 1
        body = self.block()
        self.functions -= 1
        self.loops = loops
        return body

    def params(self):
        self.expect("(")
        seen, defaulted = set(), []

        def param():
            tok = self.tok
            name = self.name("a parameter name")
            if name in seen:
                self.error(f"duplicate parameter {name!r}", tok)
            seen.add(name)
            self.expect(":")
            type_ = self.type()
            default = self.expression() if self.accept("=") else None
            if default:
                defaulted.append(name)
            elif defaulted:
                self.error("a parameter without a default follows one with a default", tok)
            return Node("Param", tok, name=name, type=type_, default=default)

        return self.comma_list(")", param)

    def type(self):
        tok = self.tok
        if self.accept("fn"):
            self.expect("(")
            params = self.comma_list(")", self.type)
            returns = self.type() if self.accept("->") else None
            node = Node("FnType", tok, params=params, returns=returns)
        else:
            name = self.dotted() if tok.kind == "NAME" else self.name("a type")
            args = self.comma_list("]", self.type) if self.accept("[") else []
            node = Node("Type", tok, name=name, args=args)
        if self.accept("?"):
            node = Node("Optional", tok, inner=node)
        return node

    def type_decl(self):
        tok = self.advance()
        keyword = tok.value
        name = self.name()
        parents = []
        if self.at("("):
            if keyword == "struct":
                self.error("structs have no parents")
            self.advance()
            parents = self.comma_list(")", self.type)
        self.expect(":")
        self.newline()
        self.kind("INDENT", "an indented block")
        members = []
        while self.tok.kind != "DEDENT":
            if self.at("fn"):
                members.append(self.function(method=True, body=keyword != "interface"))
            elif self.accept("pass"):
                self.newline()
            elif self.tok.kind == "NAME" and keyword != "interface":
                field = self.advance()
                self.expect(":")
                type_ = self.type()
                self.newline()
                members.append(Node("Field", field, name=field.value, type=type_))
            else:
                self.error(f"not allowed in a {keyword}: {self.found()}")
        self.advance()
        return Node(keyword.title(), tok, name=name, parents=parents, members=members)

    def enum(self):
        tok = self.expect("enum")
        name = self.name()
        self.expect(":")
        self.newline()
        self.kind("INDENT", "an indented block")
        values = []
        while self.tok.kind != "DEDENT":
            at = self.tok
            value = self.name("an enum value")
            if value in values:
                self.error(f"duplicate enum value {value!r}", at)
            values.append(value)
            self.newline()
        self.advance()
        return Node("Enum", tok, name=name, values=values)

    # ----- statements -----
    def block(self):
        self.expect(":")
        self.newline()
        self.kind("INDENT", "an indented block")
        body = []
        while self.tok.kind != "DEDENT":
            body.append(self.statement())
        self.advance()
        return body

    def variable(self):
        tok = self.advance()
        name = self.name()
        type_ = self.type() if self.accept(":") else None
        self.expect("=")
        value = self.expression()
        self.newline()
        return Node(tok.value.title(), tok, name=name, type=type_, value=value)

    def statement(self):
        tok = self.tok
        if self.at("let", "const"):
            return self.variable()
        if self.at("fn") and self.tokens[self.pos + 1].kind == "NAME":
            return self.function()
        if self.accept("if"):
            branches = [Node("Branch", tok, test=self.expression(), body=self.block())]
            while self.at("elif"):
                at = self.advance()
                branches.append(Node("Branch", at, test=self.expression(), body=self.block()))
            orelse = self.block() if self.accept("else") else []
            return Node("If", tok, branches=branches, orelse=orelse)
        if self.accept("while"):
            test = self.expression()
            return Node("While", tok, test=test, body=self.loop_body())
        if self.accept("for"):
            name = self.name()
            self.expect("in")
            iterable = self.expression()
            return Node("For", tok, name=name, iterable=iterable, body=self.loop_body())
        if self.at("match"):
            return self.match()
        if self.at("try"):
            return self.try_()
        if self.at("break", "continue", "pass"):
            self.advance()
            if tok.value != "pass" and not self.loops:
                self.error(f"{tok.value} outside a loop", tok)
            self.newline()
            return Node(tok.value.title(), tok)
        if self.at("return", "raise"):
            self.advance()
            if tok.value == "return" and not self.functions:
                self.error("return outside a function", tok)
            value = None
            if self.tok.kind != "NEWLINE":
                value = self.expression()
            self.newline()
            return Node(tok.value.title(), tok, value=value)

        target = self.expression()
        op = self.accept("=", "+=", "-=", "*=", "/=")
        if op:
            if target.kind not in ("Name", "Member", "Index"):
                self.error("cannot assign to this", op)
            value = self.expression()
            self.newline()
            return Node("Assign", op, op=op.value, target=target, value=value)
        self.newline()
        return Node("ExprStmt", tok, value=target)

    def loop_body(self):
        self.loops += 1
        body = self.block()
        self.loops -= 1
        return body

    def match(self):
        tok = self.expect("match")
        subject = self.expression()
        self.expect(":")
        self.newline()
        self.kind("INDENT", "an indented block")
        cases, wildcard = [], False
        while self.tok.kind != "DEDENT":
            at = self.expect("case")
            if wildcard:
                self.error("no case can follow 'case _'", at)
            pattern = self.expression()
            if pattern.kind == "Name" and pattern.name == "_":
                pattern, wildcard = None, True
            cases.append(Node("Case", at, pattern=pattern, body=self.block()))
        self.advance()
        return Node("Match", tok, subject=subject, cases=cases)

    def try_(self):
        tok = self.expect("try")
        body = self.block()
        handlers = []
        while self.at("except"):
            at = self.advance()
            type_ = self.type()
            name = self.name() if self.accept("as") else None
            handlers.append(Node("Except", at, type=type_, name=name, body=self.block()))
        final = self.block() if self.accept("finally") else []
        if not handlers and not final:
            self.error("try needs except or finally", tok)
        return Node("Try", tok, body=body, handlers=handlers, final=final)

    # ----- expressions, lowest precedence first -----
    def expression(self):
        return self.or_()

    def binary(self, ops, operand):
        left = operand()
        while self.at(*ops):
            op = self.advance()
            left = Node("Binary", op, op=op.value, left=left, right=operand())
        return left

    def or_(self):
        return self.binary(("or",), self.and_)

    def and_(self):
        return self.binary(("and",), self.not_)

    def not_(self):
        if self.at("not"):
            tok = self.advance()
            return Node("Unary", tok, op="not", operand=self.not_())
        return self.comparison()

    def comparison(self):
        left = self.sum()
        if self.at(*COMPARISONS):
            op = self.advance()
            left = Node("Binary", op, op=op.value, left=left, right=self.sum())
            if self.at(*COMPARISONS):
                self.error("comparisons don't chain; use 'and'")
        return left

    def sum(self):
        return self.binary(("+", "-"), self.term)

    def term(self):
        return self.binary(("*", "/", "%"), self.unary)

    def unary(self):
        if self.at("-"):
            tok = self.advance()
            return Node("Unary", tok, op="-", operand=self.unary())
        return self.power()

    def power(self):
        # right-associative and tighter than unary minus on the left: -2 ** 2 == -4
        base = self.postfix()
        if self.at("**"):
            op = self.advance()
            return Node("Binary", op, op="**", left=base, right=self.unary())
        return base

    def postfix(self):
        node = self.atom()
        while True:
            tok = self.tok
            if self.accept("("):
                node = Node("Call", tok, func=node, args=self.arguments())
            elif self.accept("["):
                index = self.expression()
                self.expect("]")
                node = Node("Index", tok, object=node, index=index)
            elif self.accept("."):
                if self.tok.kind == "SPECIAL":
                    if self.tok.value not in SPECIALS or node.kind != "Super":
                        self.error("special methods can only be named through super")
                    name = self.advance().value
                else:
                    name = self.name("a member name")
                node = Node("Member", tok, object=node, name=name)
            else:
                return node

    def arguments(self):
        named = set()

        def argument():
            tok = self.tok
            if tok.kind == "NAME" and self.tokens[self.pos + 1].value == "=" \
                    and self.tokens[self.pos + 1].kind == "OP":
                self.pos += 2
                if tok.value in named:
                    self.error(f"argument {tok.value!r} given twice", tok)
                named.add(tok.value)
                return Node("Named", tok, name=tok.value, value=self.expression())
            if named:
                self.error("positional argument after a named one", tok)
            return self.expression()

        return self.comma_list(")", argument)

    def atom(self):
        tok = self.tok
        if tok.kind == "INT":
            self.advance()
            return Node("Int", tok, value=int(tok.value))
        if tok.kind == "FLOAT":
            self.advance()
            return Node("Float", tok, value=float(tok.value))
        if tok.kind == "STRING":
            self.advance()
            return Node("Str", tok, value=self.string(tok))
        if tok.kind == "FSTRING":
            self.advance()
            return Node("FString", tok, parts=self.fstring(tok))
        if tok.kind == "NAME":
            self.advance()
            return Node("Name", tok, name=tok.value)
        if self.accept("true", "false"):
            return Node("Bool", tok, value=tok.value == "true")
        if self.accept("nil"):
            return Node("Nil", tok)
        if self.accept("self"):
            return Node("Self", tok)
        if self.accept("super"):
            if not self.at("."):
                self.error("expected '.' after super")
            return Node("Super", tok)
        if self.accept("("):
            node = self.expression()
            self.expect(")")
            return node
        if self.accept("["):
            return Node("List", tok, items=self.comma_list("]", self.expression))
        if self.accept("{"):
            def entry():
                at = self.tok
                key = self.expression()
                self.expect(":")
                return Node("Entry", at, key=key, value=self.expression())
            return Node("Map", tok, entries=self.comma_list("}", entry))
        if self.accept("fn"):
            params = self.params()
            returns = self.type() if self.accept("->") else None
            self.expect(":")
            return Node("Lambda", tok, params=params, returns=returns, body=self.expression())
        self.error(f"expected an expression, found {self.found()}")

    # ----- strings -----
    def unescape(self, text, tok):
        out, chars = [], iter(text)
        for c in chars:
            if c == "\\":
                e = next(chars, "")
                if e not in ESCAPES:
                    self.error(f"unknown escape \\{e}", tok)
                c = ESCAPES[e]
            out.append(c)
        return "".join(out)

    def string(self, tok):
        return self.unescape(tok.value[1:-1], tok)

    def fstring(self, tok):
        """Split into str chunks and expression nodes. {{ and }} are literal braces."""
        body, parts, text, i = tok.value[2:-1], [], "", 0
        while i < len(body):
            c = body[i]
            if c == "\\":
                text += body[i:i + 2]
                i += 2
            elif body[i:i + 2] in ("{{", "}}"):
                text += c
                i += 2
            elif c == "}":
                self.error("single '}' in f-string", tok)
            elif c == "{":
                depth, end = 1, i + 1
                while end < len(body):
                    depth += {"{": 1, "}": -1}.get(body[end], 0)
                    if not depth:
                        break
                    end += 1
                if depth:
                    self.error("unclosed '{' in f-string", tok)
                if text:
                    parts.append(self.unescape(text, tok))
                    text = ""
                parts.append(self.embedded(body[i + 1:end], tok, tok.col + 2 + i + 1))
                i = end + 1
            else:
                text += c
                i += 1
        if text:
            parts.append(self.unescape(text, tok))
        return parts

    def embedded(self, source, tok, col):
        try:
            tokens = lex(source.strip())
            for t in tokens:  # report positions in the real file
                t.line, t.col = tok.line, col + t.col - 1
            sub = Parser(tokens)
            node = sub.expression()
            sub.newline()
            if sub.tok.kind != "EOF":
                sub.error("unexpected text in f-string")
        except VoyError as e:
            msg = str(e).split(": ", 1)[1]
            raise VoyError(f"in f-string: {msg}", tok.line, col) from None
        return node
