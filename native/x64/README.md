# Emperor x86-64

Emperor x86-64 is an experimental assembly language for bounded unsigned functions. A program is a [canonical instruction stream](contract.md#byte-grammar) of at most 128 bytes. The optional text spelling uses explicit registers. Both routes use the same independent byte checker.

The [assembler](assemble.inc), [checker](check.s), [library writer](library.inc) and [Windows command](emx.s) are written in x86-64 assembly. The emitted functions require no Emperor engine, allocator, system call or scripting runtime. A host application supplies the surrounding workflow.

## Binary input

With a built `emx.exe` in `out`, these commands require only the executable, the binary inputs and Windows x64. Use fresh file names. Each function gets a name at the application boundary.

```powershell
.\out\emx.exe check native\x64\examples\credit.bin
.\out\emx.exe pack out\accounts.dll credit native\x64\examples\credit.bin sum native\x64\examples\sum.bin
.\out\emx.exe verify out\accounts.dll
.\out\emx.exe wrap credit native\x64\examples\credit.bin out\credit.obj
```

`pack` produces a ready-to-load DLL. `wrap` produces an object for an application that already has a link step. The [library format](library.md) specifies the accepted subset. A valid file may still compute the wrong value. Compare each artifact to an approved build before use.

## Concurrency

Use a separate result slot per concurrent invocation by default. For one jointly updated word, select the [shared profile](concurrency.md) explicitly. The caller supplies stable aligned storage, handles a lost comparison and controls the retry budget.

```powershell
.\out\emx.exe --shared check native\x64\examples\claim.bin
.\out\emx.exe --shared pack out\shared.dll claim native\x64\examples\claim.bin
.\out\emx.exe --shared verify out\shared.dll
```

[Run the Windows comparison](../../desktop/concurrency/README.md) or examine the [measured cost per update](../../bench/x64/concurrency.md).

## A first function

[credit.emx](examples/credit.emx) accepts a balance in RCX, an increment in RDX and a ceiling in R8. An initial balance above the ceiling is invalid. Otherwise the result is the smaller of the mathematical sum and the ceiling.

```asm
cmp rcx, r8
ja reject
mov rax, r8
sub rax, rcx
jc overflow
cmp rax, rdx
cmova rax, rdx
add rax, rcx
jc overflow
commit
```

After the first two lines the balance fits. Subtraction computes the room left. The conditional move selects the smaller of the room and the increment. Adding that amount to the balance cannot exceed the ceiling. This ordering also works when adding the original increment would have overflowed.

All the instructions through the final carry test correspond directly to Intel mnemonics. The assembler supplies two fixed branch targets and expands `commit` into the [three exits](contract.md). The entire function occupies 43 bytes. It reads no memory operands from the caller's data. The success exit stores one eight-byte result through R9.

## Build on Windows x64

Run these commands in PowerShell at the repository root. Building the tool itself requires LLVM's Clang and LLD on PATH or the environment variables `CLANG` and `LLD` set to full executable paths. To start from the optional text form, use these commands.

```powershell
.\native\x64\build.cmd
.\out\emx.exe --raw native\x64\examples\credit.emx out\credit.bin
.\out\emx.exe check out\credit.bin
.\out\emx.exe object credit native\x64\examples\credit.emx out\credit.obj
.\out\emx.exe library out\credit.dll credit native\x64\examples\credit.emx
.\out\emx.exe verify out\credit.dll
```

The command refuses to replace an existing file. Each symbol has one to eight ASCII letters, digits or underscores. The first character must be a letter or underscore. For `library` and `pack`, supply 1–16 name and file pairs in strictly increasing ASCII name order. `check` accepts the exact body plus exits. `verify` checks the entire Emperor DLL as data. Neither mode executes the file. COFF objects require a separate link check.

Exit 0 indicates success. Exit 1 indicates rejected source or instructions. Exit 2 indicates a usage, path, file or reporting error. A syntax error identifies the source line. The independent checker gives a single structural error. Use trusted local paths and directories. Publication uses a flushed temporary sibling and a rename without replacement. A reporting failure can follow publication. Check both the command status and the intended artifact.

## Call it from an existing language

Build [credit](examples/credit.emx), [reserve](examples/reserve.emx) and [sum](examples/sum.emx) into a DLL in a new directory.

```powershell
.\native\x64\examples.cmd out\leaves
```

A Windows x64 C caller can link the individual `out\leaves\credit.obj` with its own application or resolve the named export from the DLL. The declaration is the same.

```c
#include <stdint.h>
uint32_t credit(uint64_t balance, uint64_t increment, uint64_t cap, uint64_t *out);
```

A Python caller can use the same DLL directly. Run from the repository root with 64-bit CPython.

```python
import ctypes as ct
from pathlib import Path

lib = ct.CDLL(str(Path("out/leaves/examples.dll").resolve()))
u64 = ct.c_uint64
credit = lib.credit
credit.argtypes = (u64, u64, u64, ct.POINTER(u64))
credit.restype = ct.c_uint32

value = u64()
status = credit(10, 4, 18, ct.byref(value))
if status != 0:
    raise RuntimeError(status)
print(value.value)  # 14
```

Check input types and ranges before conversion. A foreign-function binding can truncate or wrap arguments. In this private example, a nonzero status leaves the previous word **unchanged**. Never treat it as a fresh result.

## Relationship to Emperor Core

| Question | Native x86-64 | Existing [Core](../../spec/README.md) |
|---|---|---|
| What runs? | A linked x86-64 function | An `.emp` image evaluated by an engine |
| How is work bounded? | At most 110 private or 95 shared body bytes plus fixed framing | Per-invocation step budget and profile-specific checks |
| What crosses the boundary? | Three u64 values, one word pointer and a status | A mailbox containing inputs, program and result |
| Who handles failure? | Caller checks status before using the output | Caller checks a result record with a diagnostic offset |
| What is portable? | Same machine instructions on compatible x86-64 callers | Same image on conforming engines |

Existing `.emp` and `.emps` programs retain their formats. The native assembler neither translates them nor accepts them as native executable files. [Folio](../../apps/folio/native/README.md) uses native navigation in its Windows GUI and keeps the document workflow in Core. [Rook](../../systems/rook/README.md) combines native functions with Core policy and task images in a freestanding guest. A future port to another processor would need its own encodings, ABI and independent checks.

The native subset covers register arithmetic and one private result or conditional shared update. General memory access, loops, calls, interrupts and full applications are outside it. The [warm call measurements](../../bench/x64/README.md) vary by function. Neither deployment qualification nor a general speed advantage follows.

[Instruction contract](contract.md) · [Verification and limitations](verification.md) · [Emperor](../../README.md)
