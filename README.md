# Voy

A compiled and interpreted language. The design is in [SPEC.md](SPEC.md).

So far: preprocessor, lexer and parser. Nothing type checks or runs yet.

```
python -m voy parse examples/tour.voy
python -m voy lex examples/machine.voy -D DEBUG
python -m unittest discover -s tests -t .
```
