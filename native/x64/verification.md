# Checking the native functions

The question for this subset is whether three routines can execute directly as native instructions while retaining explicit unsigned arithmetic and failure behavior. The answer is supported for the [declared calling convention](contract.md) and the examples below. Replacing the full engine remains open.

## Reproduce

Start in a trusted checkout on Windows x64 with Clang, LLD and 64-bit CPython 3.11 or later. The first two commands build the new tools and the existing comparison engines. Python is a test driver. The resulting objects have no interpreter dependency.

```powershell
.\native\x64\build.cmd
python -B -O tools/build.py
python -B -O tests/x64.py
python -B -O tests/x64_library.py
python -B -O tests/x64_frames.py
python -B -O tests/x64_check.py
python -B -O tests/x64_proof.py
python -B -O tests/x64_guest.py
```

The optional symbolic check uses the Python packages `capstone` and `z3-solver`. The recorded run used package versions 5.0.9 and 5.5.0.0 respectively. The optional guest command builds the fixtures without starting a VM. To repeat the boots, install [the PCP-OS Research fixture](../../pcpos/README.md) and its dependencies. In a private checkout, run the following command with the lab root that contains the VM and QEMU directories.

```powershell
python -B -O tests/x64_guest.py --work PATH_TO_LAB
```

## Private execution and encoding

[The execution tests](../../tests/x64.py) ran on an Intel Core i5-10210U under Windows x64. Each example was assembled as a raw body and a COFF object. The tests checked the entire object layout including zero relocations, compared the bytes at the linked DLL export with the raw body and compared the raw body with Clang 15.0.1 using an explicit expansion of the three exits. Another 36 source cases covered register pairs and condition encodings without executing them.

| Function | Instruction bytes including exits | Native calls | Oracle |
|---|---:|---:|---|
| [credit](examples/credit.emx) | 43 | 55,512 | Reject invalid balance first, then cap the unbounded sum |
| [reserve](examples/reserve.emx) | 46 | 85,665 | Clear the lowest one bit, preserving zero |
| [sum](examples/sum.emx) | 31 | 1,331 | Return 33 if the mathematical sum exceeds the u64 range |

Each call checked the status, result word and two surrounding words. The first two [existing images](../../examples/direct/README.md) also ran with sufficient budget and were checked against their complete original result contracts. The shared comparison covers status and successful value. On a failure, the old result contains zero and the native caller retains its previous word. The native procedure does not return a bytecode offset or a step counter. There is no per-call budget parameter.

[The checker tests](../../tests/x64_check.py) passed 616,913 cases at each edge of a non-executable buffer between inaccessible pages, plus 22 invalid lengths and 129 null checks. The cases cover register initialization, ModRM fields, prefixes, short jump targets, truncations and changes to each exit byte. Only the checker runs in that test. Candidate bytes remain data. These observations do not establish verifier correctness on every possible input.

## Mathematical check

[The bit-vector test](../../tests/x64_proof.py) decodes the three private examples and the shared example with Capstone. It models the selected instructions, explicit failure paths and the fixed final stores in Z3. The specification uses 66-bit arithmetic for sums so that a wrapped implementation cannot pass by construction. For each example the solver found no input or prior output word that violated the modeled contract. This result assumes the decoder, flag model, calling assumptions and solver. It is not a formal refinement of the assembler, hardware or Windows loader.

A single changed condition in credit, `cmovb` in place of `cmova`, is structurally legal. The checker accepted that variant and the mathematical check found a counterexample. The variant was never called. With balance 10, increment 4 and ceiling 18, the incorrect comparison would return 18 instead of 14.

## Application boundary

[Library tests](../../tests/x64_library.py) used a private working directory with an empty PATH. One case had only the native tool and the three binary inputs. For each count from 1 to 16, the tests compared both input routes with a separately written PE serializer. Windows loaded the two 16-export files at distinct addresses, resolved each name and ordinal, and ran four input triples per function. The tests also exercised stale input suffixes, truncation, duplicate names, ordering, oversized bodies, failed late inputs, refusal to replace a file, altered metadata, padding and machine code. The valid but incorrect conditional move passed the structural check as expected. No modified test DLL was loaded.

[Native call measurements](../../bench/x64/README.md) use the same generated library. They include the caller's loop and distinguish the result for each function.

## Core packaging

The [Core build](../../tools/build.py) assembles ELF by default. For Windows COFF it supplies `-Wa,-defsym,EMP_COFF=1`. The [entry](../../engine/run.s) records eight nonvolatile pushes for Windows and marks ELF objects with a non-executable stack note. The flat bytes for all three builds stayed unchanged. The compact SHA-256 is `68b252b064fce6749e4d3a0c369eec06bd70ad89772eb7329e907f6a269f1d90`.

[Object and frame tests](../../tests/x64_frames.py) inspect all three ELF notes and the exact Windows function boundaries and unwind records. Windows [RtlVirtualUnwind](https://learn.microsoft.com/en-us/windows/win32/api/winnt/nf-winnt-rtlvirtualunwind) reconstructed the synthetic return address, caller stack pointer and eight saved register values at 18 instruction positions per DLL. The [standard runner](../../cmd/windows.s) links the described engine object. The command tests cover functional behavior. The synthetic unwind checks apply only to the three engine exports. Flat bytes embedded in other tools carry no Windows frame table by themselves.

The [three-way comparison](../../tests/reference.py) matched 9,847 host cases across Core, Rust and Python, including six invalid image lengths. This evidence concerns the portable profiles. It supplies no proof for the native library format.

## Shared updates

With the tools above, also install `unicorn` and `iced-x86` for the test driver. The recorded runs used 2.1.4 and 1.21.0 respectively. The [Lean file](../../proof/NativeClaim.lean) needs only Lean 4.19 and its standard library.

```powershell
python -B -O tests/x64_shared.py
python -B -O tests/x64_shared_check.py
python -B -O tests/x64_mutations.py
python -B -O tests/x64_guest.py --shared --work PATH_TO_LAB
lean proof/NativeClaim.lean
```

* [Instruction and container checks](../../tests/x64_shared.py) compared the 46-byte `claim` with an explicit LLVM assembly, rebuilt the COFF object and 1- and 16-export libraries, rejected cross-profile use and exercised 343 native input triples. In Unicorn the driver paused each of three callers after its load. All 90 orders respecting those three load-before-decision constraints passed for four data sets. A separate control showed that restoring the original value permits a successful comparison. These are simulated schedules of two relevant events per attempt.
* [Checker checks](../../tests/x64_shared_check.py) passed 533,279 cases at both guard-page edges, plus length, null and private-entry checks. The [mutation test](../../tests/x64_mutations.py) substituted all other values at every byte of the four examples and two additional shared streams. Of 90,780 substitutions, 4,563 were admitted and 86,217 rejected. An iced-x86 body decoder with separate data-flow checks agreed on the decisions. It shares the fixed templates with the tests. Capstone and iced-x86 agreed on instruction boundaries for accepted cases. None of the mutations were executed.
* [The symbolic test](../../tests/x64_proof.py) models the snapshot separately from the word at the decision. It found no status or word mismatch under the assumed atomic compare and exchange. An admitted change from strict to inclusive rejection failed at equality. Lean proves conservation and the cap bound for the abstract comparison rule, and checks a lost update with a blind store. Neither step proves a refinement from arbitrary bytes or the correctness of the host.
* The [PCP-OS and firmware fixtures](guest.inc) used the same pinned code as Windows. They returned `EMX 15RfOO0Rf` and `XEMX 15RfOO0Rf` for nine sequential cases. The [normal run](../../evidence/x64/emx_calls_shared.json) and [incorrect expectation](../../evidence/x64/emx_wrong_shared.json) differed as intended on case three. Each guest had **one** virtual CPU. Contention was measured separately on [Windows](../../bench/x64/concurrency.md).

## Guest observations

The [guest driver](../../tests/x64_guest.py) pins the raw routine digests and verifies that the same payload occurs exactly once in both executable files. The [fixture](guest.inc) supplies Windows-compatible register arguments, calls the three leaves directly, and checks the full return statuses and output words before reporting one character per call.

| QEMU environment | Nine expected results | Deliberately wrong expectation on call 3 |
|---|---|---|
| PCP-OS Research | `EMX efeR0ecOO`, application exit 0 | `EMX ef.......`, application exit 1 |
| After UEFI boot services exit | `XEMX efeR0ecOO`, emulator exit 33 | `XEMX ef.......`, emulator exit 35 |

The leading X marks the firmware handoff. Lowercase hex characters show the low result digits. R marks a rejected balance and O marks arithmetic overflow. The failure control changes an expected value while keeping the functions identical. The emulator's exit codes are fixture conventions. [Normal receipt](../../evidence/x64/emx_calls.json) · [Failure control](../../evidence/x64/emx_wrong.json)

Both guests used disposable, offline virtual machines with the same QEMU x86-64 emulation and host. This checks two callers of the raw functions. The guest observations do not cover the Windows DLL loader, physical firmware, other processors, guest timing, fault handling or whole-application migration.
