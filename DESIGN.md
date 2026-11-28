# Voy design document

[SPEC.md](SPEC.md) says what the language looks like. This document says how it behaves and how it gets built.
Items marked *(proposed)* haven't been explicitly approved.

## 1. Goals

- **Uses:** command-line tools and games.
- **Top priority:** simple to build. When in doubt, pick the design with less compiler and runtime code.
- **Platforms:** Windows and Linux.
- **First usable version:** the compiler. The interpreter follows.

### Not in v1
- Concurrency (threads, async, coroutines).
- Graphics and input. Games come later through C libraries via `extern`.
- REPL, formatter, package manager.
- User-defined generics.
- macOS, MSVC, cross-compiling.

## 2. Toolchain

- The compiler is written in Python *(proposed: 3.11+, for `tomllib`)*.
- It emits C and builds it with GCC.
- Compiled programs use GMP (big `int`, `fract`) and the Boehm GC.
- **Linux:** GCC, GMP and Boehm GC development packages from the distribution.
- **Windows:** MSYS2 with its MinGW-w64 GCC, GMP and GC packages (UCRT64 environment *(proposed)*).
- Each platform builds its own binaries.

## 3. Command line

| Command | Does | Arrives |
|---|---|---|
| `voy check` | Parse and type check | Milestone 1 |
| `voy build` | Produce a native executable | Milestone 2 |
| `voy run` | Build, then run *(proposed; uses the interpreter once it exists)* | Milestone 2 |
| `voy test` | Build and run `@test` functions | Milestone 3 |

`-D FLAG` sets a preprocessor flag. `lex` and `parse` stay as debugging commands.

## 4. Projects and modules

A `voy.toml` marks the project root:

```toml
[project]
name = "mytool"
source = "src"        # (proposed)
entry = "main"        # (proposed) module holding _main

[build]
flags = []            # (proposed) preprocessor flags always set
```

- `import a.b` loads `<source>/a/b.voy`; names are then used as `a.b.Name` *(proposed)*.
- `from a.b import Name` brings in one name.
- *(proposed)* Import cycles are a compile error.
- *(proposed)* A top-level name starting with `_` is private to its module. `_main` is found by the compiler anyway.
- *(proposed)* Top-level `const` values must be computable at compile time, so there is no module initialization order.

## 5. Compiler pipeline

```
source -> preprocessor -> lexer -> parser -> resolver -> type checker -> lowering -> C -> GCC
          (done)          (done)   (done)
```

| Stage | Job |
|---|---|
| Resolver | Load modules, bind names, find captured variables |
| Type checker | Infer and check types, narrow `T?`, mark runtime checks for `dyn` |
| Lowering | Turn the typed tree into a simple IR: temporaries, jumps, explicit error checks |
| C emitter | Print the IR as C |

The IR is what the later interpreter executes, so both modes share everything before it.

## 6. Static rules

- **Scopes:** *(proposed)* block scoped; redeclaring a name that is visible from an enclosing local scope is an error.
- **Constants:** `const` prevents reassigning the name. *(proposed)* The object it refers to can still change.
- **Inference:** `let x = value` takes the type of the value. *(proposed)* Empty `[]` and `{}` need an annotation.
- **Numbers:** `int` widens to `float` or `fract`. `float` and `fract` never mix implicitly. `int / int` is `fract`.
- **Subtypes:** a class is assignable to its parent and its interfaces; `T` is assignable to `T?`.
- **Containers:** *(proposed)* `list[Child]` is not a `list[Base]`.
- **Nil:** `if x != nil` narrows a local. *(proposed)* Assigning to it, or capturing it in a closure that assigns it, ends the narrowing.
- **Fields:** *(proposed)* `$init` must set every non-optional field before using `self`; optional fields start as `nil`.
- **Overrides:** *(proposed)* parameter and return types must match exactly.
- **Access:** `_name` is usable inside its class; `__name` also in subclasses.
- **Match:** all enum values, or `case _`.
- **Returns:** *(proposed)* every path of a function with `-> T` must return or raise.

### `dyn`
Anything can be done with a `dyn` value: member access, calls, operators. Each is checked at runtime.
*(proposed)* Passing a `dyn` where a static type is expected inserts a check at that point.

## 7. Runtime behavior

- **Sharing:** lists, maps and class objects are shared references. Structs are copied.
- **Strings:** immutable *(proposed)*. Indexing and `len` count Unicode code points.
- **Errors:** bad index, division by zero, failed `dyn` check and similar raise exceptions. An uncaught one prints a stack trace with files and lines.
- **Equality:** *(proposed)* by content for numbers, strings, lists, maps and structs; by identity for objects unless `$eq` is defined.
- **Maps:** *(proposed)* keep insertion order. Keys are `int`, `str`, `bool`, `fract` or enums.
- **Closures:** *(proposed)* capture variables, not copies of their values.
- **Evaluation order:** *(proposed)* left to right. Lowering to temporaries guarantees this, since C doesn't.
- **Default arguments:** *(proposed)* evaluated at each call.
- **Floats:** *(proposed)* `float` division by zero raises, as in Python.

## 8. C backend

| Voy | C representation *(proposed)* |
|---|---|
| `int` | 64-bit fast path, switching to a GMP `mpz_t` on overflow |
| `float` | `double` |
| `fract` | GMP `mpq_t`, always reduced |
| `bool` | `bool` |
| `str` | Pointer to an immutable UTF-8 buffer with a code point count |
| `list`, `map` | Pointer to a runtime struct |
| class | Pointer to a struct with a vtable; a child starts with its parent's layout |
| interface value | Object pointer plus a method table |
| struct | C struct passed by value |
| closure | Function pointer plus environment pointer |
| `T?` | Null pointer, or a presence flag for value types |
| `dyn` | Tagged value |

- **Overflow:** use GCC's `__builtin_add_overflow` family.
- **Exceptions** *(proposed)*: a pending-error flag checked after each call that can raise. This is slower than `setjmp`/`longjmp` but much easier to get right.
- **Memory:** everything is allocated through Boehm GC. GMP must be pointed at it with `mp_set_memory_functions`, or big numbers leak.
- **Strings:** indexing UTF-8 by code point is linear. *(proposed)* Accept that, with a fast path for ASCII.

## 9. Calling C

```
@extern("c", "m")
fn sqrt(x: float) -> float
```

- Compiled mode only. The second argument becomes `-lm`.
- Parameter types: `float`, `c_int`, `c_uint`, `c_long`, `c_size`, `c_ptr`, `c_str`.
- An `int` that doesn't fit raises an error.
- *(proposed)* `c_str` copies in both directions. C must not keep a pointer to GC memory.
- *Later, for games:* C struct layouts and callbacks. Neither is designed.

## 10. Standard library

Methods on `str`, `list` and `map`, named like Python's, and the modules `math`, `files`, `time`, `random`.
*(proposed)* Built in without import: `print`, `len`, `range`, `div`, `assert`, `int`, `float`, `fract`, `str`.
Function lists get written when each module is built.

## 11. Testing

```
@test
fn adds_fractions():
    assert(1 / 3 + 1 / 6 == 1 / 2)
```

- `@test` marks a function with no parameters and no return value. The parser doesn't accept it yet.
- *(proposed)* `voy test` searches every module under the source root, reports each failure and exits non-zero if any fail.
- The compiler itself is tested with Python `unittest`: expected errors for the checker, expected output for compiled programs. The interpreter must later pass the same output tests.

## 12. License

The compiler is GPLv3. The runtime linked into compiled programs gets a **runtime exception**, so those programs aren't bound by the GPL.

- The exception text still has to be written and added before the runtime ships.
- The exception can't cover GMP, which has its own terms (LGPLv3 or GPLv2). *(proposed)* Link GMP dynamically, and check its terms before distributing programs.

## 13. Milestones

1. **Check:** `voy.toml`, resolver, type checker, `voy check`.
2. **Compile:** lowering, C emitter, runtime, `voy build` and `voy run`. Start with numbers and functions, then collections, classes, closures, exceptions, `dyn`.
3. **Usable:** standard library, `extern`, `@test` and `voy test`. This is the first usable version.
4. **Interpret:** bytecode VM running the same IR.

## 14. Main risks

- Three number types plus `dyn` make the checker and runtime much larger than a single-number language. This works against the "simple to build" priority.
- A Python-hosted compiler is fine; a Python interpreter will be slow, especially for games.
- Windows setup depends on MSYS2 being installed correctly.
