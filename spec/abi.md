# x86-64 execution interface

The entry point is `emp_run`. The flat image begins at this entry. The Windows build exports `acr_run` as an alias. The Linux adapter names are `emp_sysv` and `acr_sysv`. The `acr_` names preserve binary compatibility. Neither entry point implements an [Adversarial Claim Review procedure](scope.md).

The caller passes the base address of a 16384-byte mailbox in RCX, aligned to 16 bytes. Entry uses the x64 register convention. The caller provides 32 bytes of call home space, a valid return address, RSP congruent to 8 modulo 16 on entry, 128 writable bytes below entry RSP, a clear direction flag and ordinary flat 64-bit execution. Unaligned integer loads must be supported. RBX, RBP, RSI, RDI, R12–R15, vector registers and caller stack position are preserved. The direction flag is clear on return. RAX, RCX, RDX, R8–R11 and arithmetic flags are volatile. Result data reside only in the mailbox.

| Offset range inclusive | Bytes | Role |
|---|---:|---|
| 0–287 | 288 | Result, fully overwritten on every return |
| 288–495 | 208 | Ignored, preserved |
| 496–511 | 16 | Four little-endian u32 fields for image length, input length, step budget, ignored |
| 512–767 | 256 | Input storage |
| 768–1023 | 256 | Ignored, preserved |
| 1024–9231 | 8208 | Image storage |
| 9232–10239 | 1008 | Ignored, preserved |
| 10240–16383 | 6144 | Private temporary storage, zero on return |

All bytes from 288 through 10239 are preserved. Report oversized length fields without fetching unavailable bytes. Never infer a length from a terminator or trailing storage. All result, request, input and image lengths are byte lengths. Step budget is a cell count.

This entry trusts its caller to supply a mapped contiguous read-write mailbox with stable exclusive ownership for the entire invocation. Code, stack and mailbox occupy disjoint nonwrapping ranges. Program bytes and input contents need no trust. The caller must supply immutable executable code and a functioning processor. No signals, concurrent writes, DMA, memory remapping or faults may change this execution environment. This is an architectural contract. It does not address speculation, timing leakage, remanence of volatile registers, hardware failures, power loss, interrupt handlers or caller actions on a returned status. The result becomes observable to the caller after return. No claim of atomic shared-memory updates is made.
