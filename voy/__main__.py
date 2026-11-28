import argparse
import sys

from .ast import dump
from .errors import VoyError
from .lexer import lex
from .parser import parse
from .preprocessor import preprocess


def main():
    ap = argparse.ArgumentParser(prog="voy")
    ap.add_argument("command", choices=["lex", "parse"])
    ap.add_argument("file")
    ap.add_argument("-D", dest="flags", action="append", default=[], metavar="FLAG")
    args = ap.parse_args()
    try:
        with open(args.file, encoding="utf-8-sig") as f:
            source = f.read()
        if args.command == "lex":
            for t in lex(preprocess(source, args.flags)):
                print(f"{t.line:>4}:{t.col:<4}{t.kind:<8}{t.value}")
        else:
            print(dump(parse(source, args.flags)))
    except OSError as e:
        sys.exit(f"voy: {e}")
    except VoyError as e:
        sys.exit(f"{args.file}:{e}")


main()
