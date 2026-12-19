# Direct source interpretation experiment

Two existing Emperor programs take a short function as data and evaluate it for an argument. There is no compilation of the input function. The programs do not emit code. Neither supports a complete source language.

From the repository root, after [building the Windows adapter](../../cmd/empdev.md), try the following. Keep the file's final LF.

```powershell
.\out\empdev.exe text examples\source\c32.emp examples\source\add.c 05000000 -
.\out\empdev.exe text examples\source\rust32.emp examples\source\add.rs 05000000 -
```

Both return 11. Try `ffffffff` as the argument. The [C function](add.c) returns 5. The [Rust function](add.rs) under checked arithmetic stops with status 37. In both cases the interpreter evaluates the multiplication before the addition.

## Source contract

The input is a 256-byte record. Bytes 0–251 are an ASCII source file of 1–252 bytes padded on the right with zeros. Bytes 252–255 are a little-endian u32 argument. A file with its own NUL cannot be distinguished from padding once framed, so the text adapter rejects such files before framing. It does not translate line endings. The bare interpreter has only the record.

The following grammars are byte-exact. Quotes delimit string literals in the grammar. LF is one byte `0a`. A number is a decimal spelling from 0 through 4294967295 with no leading zero except 0 itself.

```text
C       = "unsigned f(unsigned x){return x" (op number "u")* ";}" LF
Rust    = "pub fn f(x:u32)->u32{x" (op number "u32")* "}" LF
op      = "+" | "*"
```

- The C experiment assumes a 32-bit `unsigned int`. Both operands are of the same type. Addition and multiplication reduce modulo 2³². See [WG14 N1570](https://www.open-std.org/jtc1/sc22/wg14/www/docs/n1570.pdf), sections 6.2.5, 6.4.4.1 and 6.5.5–6.5.6. C classifies the spelling `0u` as octal zero. No other octal spellings are accepted here.
- The Rust experiment uses `u32` operands with [overflow checking](https://doc.rust-lang.org/reference/expressions/operator-expr.html#overflow) and the [Rust precedence rules](https://doc.rust-lang.org/reference/expressions.html#expression-precedence). An overflow during evaluation rejects even when a later factor would produce zero. This does not reproduce compile-time lints, panics, unwinding or diagnostics. In particular a compiler may diagnose an overflowing constant subexpression before execution.
- An unsupported spelling, a range error and Rust arithmetic overflow can all produce trap 37. A tool rejection does not imply invalid source in the full language. The expression form allows only one occurrence of x and restricts the C result to an affine map modulo 2³². It is a first check of direct interpretation.

## Implementation and challenges

Neon provided the arithmetic and digit-scanning cells and the interpretation design. Codex supplied wrappers, token boundaries, precedence management, field packing, the source transport and checks. Each file is a fixed profile 1 image. The ordinary engine executes the file, including all parsing and arithmetic. The PC adapter is responsible only for input framing and reporting.

| Binary | Bytes | Structural bound | Syntax probe |
|---|---:|---:|---|
| [c32.emp](c32.emp) | 1,304 | 16,027 | `+2u*3u` |
| [rust32.emp](rust32.emp) | 1,328 | 11,138 | `+2u32*3u32` |

The digit loop accepts its first digit and up to nine more. In the first integration, Codex's numeric example put a loop limit in the reserved z field. The engine rejected the two images at bytes 747 and 659. The correction moved that limit to k. [Tests](../../tests/source.py) reconstruct both failed images, exercise byte substitutions, distinguish zero from leading zeros and compare against an independent sum-of-products evaluator. The tests use Python. Neither interpreting a source file nor running the resulting computation requires Python.
