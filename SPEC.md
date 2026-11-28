# Voy language design (v1.2)

## Basics
- Files are `.voy`. Compiled (via C and GCC) and interpreted. Standalone CLI, written in Python.
- Indentation-based syntax. Execution starts at `fn _main()`.
- Comments are `// to end of line`.
- Static typing by default. Any variable, parameter, field or return can be `dyn`.
- `let` is reassignable, `const` is not.
- Local types are inferred; parameters, returns and fields are written out. No `-> T` means no return value.
- Garbage collected.

## Types
- `int`: starts at 64 bits and grows as needed.
- `float`: 64-bit floating point.
- `fract`: exact fraction. `int / int` gives a `fract`, so `7 / 2` is `7/2`.
- Mixing: `int` widens to `float` or `fract` automatically. `float` and `fract` need an explicit conversion.
- `str`, `bool`, `list[T]`, `map[K, V]`, `fn(int) -> float`. Generics for built-ins only. Lists are 0-based.
- Only `T?` and `dyn` can hold `nil`. `if x != nil` narrows a local `T?` to `T`.
- `f"..."` interpolation.

## Classes and data
- Single inheritance plus interfaces: `class A(Base, Iface):`. Parent call: `super.$init(...)`.
- Methods are overridable. `self` is implicit.
- Fields are declared in the class body. Leading `_` is private, leading `__` is protected (the class and its subclasses).
- Special methods start with `$`: `$init`, `$add`, `$sub`, `$mul`, `$div`, `$eq`, `$lt`, `$index`. Your own names can't contain `$`.
- Structs are value types, copied on assignment.
- Enums are plain names. `match` must cover every case or have `case _:`.

## Functions, errors, loops
- Full closures. Lambdas are one expression: `fn(x: int) -> int: x * 2`.
- `try` / `except Type as e` / `finally` / `raise`. All exceptions derive from `Error`.
- `for i in range(0, 10):`, end excluded.

## Modules, preprocessor, C
- `import m` gives `m.Name`; `from m import Name` gives `Name`. There is a built-in standard library.
- `#if` / `#elif` / `#else` / `#endif`. Code inside keeps the surrounding indentation. Flags: `voy build -D DEBUG`.
- C functions, compiled mode only:
```
@extern("c", "m")
fn sqrt(x: float) -> float
```

## Example
```
interface Producer:
    fn output(seconds: int) -> fract

class Machine(Producer):
    _rate: fract

    fn $init(rate: fract):
        self._rate = rate

    fn output(seconds: int) -> fract:
        return self._rate * seconds

fn _main():
    const m = Machine(5 / 2)
    for i in range(0, 3):
#if DEBUG
        print(f"tick {i}")
#endif
        print(f"made {m.output(i)}")
```

## C types and conversions
- Extern declarations only: `c_int`, `c_uint`, `c_long`, `c_size`, `c_ptr`, `c_str`.
- An `int` that doesn't fit the C parameter raises a catchable error.
- `fract(x)` from a `float` uses the shortest decimal that gives the same float: `fract(0.1)` is `1/10`.

## First standard library
- `str`, `list` and `map` methods, named like Python's.
- Modules: `math`, `files`, `time`, `random`.

## Further rules
- `div(a, b)` does integer division. `div(7, 2)` is `3`.
- Operators: `+ - * / % **`, comparisons, `and`, `or`, `not`, `+= -= *= /=`.
- More special methods: `$mod`, `$neg`, `$str`. `!=`, `>`, `<=`, `>=` come from `$eq` and `$lt`.
- Default and named arguments, as in Python.
- Top level holds only declarations, imports and `const`.
- `fn _main()` or `fn _main(args: list[str])`.
- Custom errors subclass `Error`: `class SaveError(Error):`.

## Parser choices (change if you like)
- `pass` marks an empty block.
- A dynamic variable is written `let x: dyn = 1`.
- `#if` and `#elif` take one flag, optionally with `not`.
- Structs may have fields and methods, but no parents.
- Comparisons don't chain (`a < b < c` is an error).
- An expression inside an f-string cannot contain a double quote.
