# Native integer function contract

The unit of review is one contiguous x86-64 instruction stream. A producer may supply the bytes directly or use the [assembler](assemble.inc). The [checker](check.s) reads the complete bytes before publication. The [library writer](library.md) can package these functions without a separate linker. The caller must ensure that its entry still points to the approved bytes and obey the ABI.

## Call boundary

This section specifies the default private profile. The optional [shared profile](concurrency.md) changes word ownership, R11, the byte limit and the exits. Never infer storage ownership from a function name.

Use the [Microsoft x64 integer calling convention](https://learn.microsoft.com/en-us/cpp/build/x64-calling-convention?view=msvc-170), including caller home space, stack alignment and a valid return address. Other environments can supply a matching wrapper. The instruction definitions follow Intel 64, [software developer's manual, volume 2](https://www.intel.com/content/www/us/en/developer/articles/technical/intel-sdm.html).

| Register | Entry | Exit |
|---|---|---|
| RCX, RDX, R8 | Three unsigned 64-bit arguments | Volatile |
| R9 | Pointer to one exclusively owned, aligned, writable u64 | Reserved throughout |
| RAX, R10, R11 | Unspecified | Volatile. EAX gives the status. |
| Other general registers | Standard caller state | Normal leaf return, no changes to nonvolatile registers |
| Arithmetic flags | Unspecified | Volatile |

The word addressed by R9 must be disjoint from code, stack and any concurrent access. The caller supplies stable executable memory, normal instruction boundaries and a functioning environment. Enter only at the first byte. Success writes RAX to the word and returns 0. A checked unsigned carry or borrow returns 33. A true rejection condition returns 37. Failure performs no output store. A stale word can still be present. A hardware fault or interruption is outside this return contract.

## Source

The private grammar follows. The shared profile reuses its body instructions with the restrictions in [Shared word contract](concurrency.md).

One function per file, at most 16,384 bytes. Use printable ASCII, tabs, LF or CRLF. An optional final newline, blank lines, spaces around commas and comments beginning with `#` are allowed. Each instruction occupies its own line. Identifiers and hex digits are lowercase. The command-line symbol name belongs to the object container. There are no user-defined labels, preprocessor, includes or expressions in the source language.

A body is a sequence of these units followed by exactly one `commit` directive. Indicated pairs occupy consecutive instruction lines, ignoring blank lines and comments.

| First instruction | Required second instruction | Rule |
|---|---|---|
| `mov D, S` | — | Copy an initialized register |
| `movabs D, 0xH` | — | Load 1 to 16 hex digits into a 64-bit register |
| `and D, S`, `or D, S`, `xor D, S` | — | Bitwise operation on two initialized operands |
| `add D, S`, `sub D, S` | `jc overflow` | Unsigned arithmetic with a mandatory failure edge |
| `cmp D, S` | `jCC reject` | Reject when the comparison holds |
| `cmp D, S` | `cmovCC T, U` | Copy U into T when the comparison holds |

D, S, T and U denote any of `rax rcx rdx r8 r10 r11`. Only the three integer arguments are initially defined. Both operands of a conditional move must already be defined, including the old destination. Even `xor rax, rax` requires an initialized RAX. Only `mov` and `movabs` introduce a new defined register. The normal exit requires RAX to be defined. These checks are structural and apply even to a path that a programmer believes unreachable.

The six condition suffixes in encoding order are `b ae e ne be a` for unsigned less, greater or equal, equal, unequal, less or equal and greater. Conditions refer to D compared with S. The spelling `jc overflow` only follows arithmetic. The spelling `jb reject` only follows comparison. Both use the same branch opcode with different targets.

## Byte grammar

The body occupies at most 110 bytes. REX is exactly `48`, `49`, `4c` or `4d`. ModRM must have mode 3. The B and R extensions select the high register bank of r/m and reg respectively. The initialized-register set is indexed by x86 register number. Fields not specified here are forbidden.

| Instruction | Bytes after REX | Operands |
|---|---|---|
| MOV, AND, OR, XOR | `89`, `21`, `09` or `31`, then ModRM | r/m = D, reg = S |
| MOVABS | `b8` through `bf`, then eight little-endian bytes | Low three opcode bits and B select D. R must be clear. |
| ADD, SUB | `01` or `29`, then ModRM, then `72 rel8` | r/m = D, reg = S. Target the overflow exit. |
| CMP and reject | `39`, ModRM, then `72` through `77` and rel8 | r/m = D, reg = S. Target the rejection exit. |
| CMP and select | `39`, ModRM, then a new REX, `0f`, `42` through `47`, ModRM | First r/m = D, reg = S. Second reg = T, r/m = U. |

Each short displacement is relative to the end of its branch. Only the two designated exits are targets. Every unit otherwise advances to its immediate successor. The assembler appends this 18-byte suffix verbatim, even when an exit is unused.

```text
49 89 01 31 c0 c3    mov [r9], rax   / xor eax, eax   / ret
b8 21 00 00 00 c3    mov eax, 33     / ret
b8 25 00 00 00 c3    mov eax, 37     / ret
```

A stream fits in 128 bytes. Each one-instruction body unit uses at least three bytes. Each two-instruction unit uses at least five. At most 44 instructions can execute in the body and at most three more in the suffix. This conservative bound excludes the caller and gives no cycle or real-time guarantee.

The [COFF container](https://learn.microsoft.com/en-us/windows/win32/debug/pe-format) has one read/execute code section, one external function symbol at offset zero and no relocations. The symbol and container are outside the raw checker's input. Changing a link command or loading a different DLL can change what runs. No component here establishes the trustworthiness of arbitrary native files.

[Examples](README.md) · [Checks](verification.md)
