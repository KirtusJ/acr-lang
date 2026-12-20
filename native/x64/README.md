# Emperor x86-64

Emperor x86-64 is an experimental assembly language for bounded unsigned functions. The assembler writes x86-64 instructions directly. An independent decoder checks the complete instruction stream before the assembler publishes either raw bytes or an AMD64 COFF object.

The [assembler](assemble.inc), [checker](check.s) and [Windows command](emx.s) are written in x86-64 assembly. The emitted functions require no Emperor engine, allocator, system call or scripting runtime. Use a host language for orchestration, files and user interfaces.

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

Run these commands in PowerShell at the repository root. Building the assembler and linking examples require LLVM's Clang and LLD on PATH or the environment variables `CLANG` and `LLD` set to full executable paths. The built assembler can produce new raw files and objects on its own.

```powershell
.\native\x64\build.cmd
.\out\emx.exe --raw native\x64\examples\credit.emx out\credit.bin
.\out\emx.exe check out\credit.bin
.\out\emx.exe object credit native\x64\examples\credit.emx out\credit.obj
```

Choose new names for outputs. The command refuses to replace an existing file. The object command takes one external symbol name of one to eight ASCII letters, digits or underscores. The first character must be a letter or underscore. The raw checker accepts the exact body plus exits, with no file header. It does not inspect the contents of a DLL or an object container.

Exit 0 indicates success. Exit 1 indicates rejected source or instructions. Exit 2 indicates a usage, path, file or reporting error. A syntax error identifies the source line. The independent checker gives a single structural error. Use trusted local paths and directories. Publication uses a flushed temporary sibling and a rename without replacement. A reporting failure can follow publication. Check both the command status and the intended artifact.

## Call it from an existing language

Build [credit](examples/credit.emx), [reserve](examples/reserve.emx) and [sum](examples/sum.emx) into a DLL in a new directory.

```powershell
.\native\x64\examples.cmd out\leaves
```

A Windows x64 C caller can link `out\leaves\examples.lib` and use this declaration.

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

Check input types and ranges before conversion. A foreign-function binding can truncate or wrap arguments. A nonzero status leaves the previous word **unchanged**. Never treat it as a fresh result.

## Relationship to Emperor Core

| Question | Native x86-64 | Existing [Core](../../spec/README.md) |
|---|---|---|
| What runs? | A linked x86-64 function | An `.emp` image evaluated by an engine |
| How is work bounded? | At most 110 bytes of forward-only body plus fixed exits | Per-invocation step budget and profile-specific checks |
| What crosses the boundary? | Three u64 values, one output pointer and a status | A mailbox containing inputs, program and result |
| Who handles failure? | Caller checks status before using the output | Caller checks a result record with a diagnostic offset |
| What is portable? | Same machine instructions on compatible x86-64 callers | Same image on conforming engines |

Existing `.emp` and `.emps` programs retain their formats. The native assembler neither translates them nor accepts them as native executable files. Existing applications such as Folio still use Core. A future port to another processor would need its own encodings, ABI and independent checks.

This first subset covers register arithmetic and a single result. General memory access, loops, calls, interrupts and full applications are outside it. A broader transition requires explicit bounds for memory and control flow, host integration, migration tests and direct measurements against comparable native code. No deployment qualification or speed advantage is claimed.

[Instruction contract](contract.md) · [Verification and limitations](verification.md) · [Emperor](../../README.md)
