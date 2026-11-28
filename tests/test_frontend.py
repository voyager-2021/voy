import pathlib
import unittest

from voy.ast import dump
from voy.errors import VoyError
from voy.parser import parse
from voy.preprocessor import preprocess

EXAMPLES = pathlib.Path(__file__).parent.parent / "examples"


def expr(source):
    return parse(f"const x = {source}\n").body[0].value


class FrontendTests(unittest.TestCase):
    def test_examples_parse(self):
        for path in EXAMPLES.glob("*.voy"):
            for flags in ((), ("DEBUG",)):
                with self.subTest(path=path.name, flags=flags):
                    dump(parse(path.read_text(), flags))

    def test_precedence(self):
        node = expr("-2 ** 2")
        self.assertEqual((node.kind, node.operand.op), ("Unary", "**"))
        self.assertEqual(expr("2 ** 3 ** 2").right.op, "**")
        self.assertEqual(expr("1 + 2 * 3").right.op, "*")

    def test_preprocessor_keeps_line_numbers(self):
        src = "#if A\na\n#elif not B\nb\n#else\nc\n#endif"
        self.assertEqual(preprocess(src, ["A"]).split("\n"), ["", "a", "", "", "", "", ""])
        self.assertEqual(preprocess(src).split("\n")[3], "b")
        self.assertEqual(preprocess(src, ["B"]).split("\n")[5], "c")

    def test_fstring(self):
        parts = expr('f"a {{b}} {c + 1}"').parts
        self.assertEqual(parts[0], "a {b} ")
        self.assertEqual(parts[1].kind, "Binary")

    def test_errors(self):
        cases = [
            "let x = 1\n", "const x = 1 < 2 < 3\n", "#if A\n", "#endif\n",
            "fn f():\n    break\n", "fn f(a: int = 1, b: int):\n    pass\n",
            "fn $init():\n    pass\n", "const x = f(a=1, 2)\n", 'const x = f"{}"\n',
            "return 1\n", "fn f():\n    1 = 2\n", "const x = a.$init\n",
            "# a comment\n", "class A:\n    fn $nope():\n        pass\n",
        ]
        for source in cases:
            with self.subTest(source=source), self.assertRaises(VoyError):
                parse(source)


if __name__ == "__main__":
    unittest.main()
