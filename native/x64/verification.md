# Checking the native functions

The question for this subset is whether three routines can execute directly as native instructions while retaining explicit unsigned arithmetic and failure behavior. The answer is supported for the [declared calling convention](contract.md) and the examples below. Replacing the full engine remains open.

## Reproduce

Start in a trusted checkout on Windows x64 with Clang, LLD and 64-bit CPython 3.11 or later. The first two commands build the new tools and the existing comparison engines. Python is a test driver. The resulting objects have no interpreter dependency.

```powershell
.\native\x64\build.cmd
python -B -O tools/build.py
python -B -O tests/x64.py
python -B -O tests/x64_check.py
python -B -O tests/x64_proof.py
python -B -O tests/x64_guest.py
```

The optional symbolic check uses the Python packages `capstone` and `z3-solver`. The recorded run used package versions 5.0.9 and 5.5.0.0 respectively. The optional guest command builds the fixtures without starting a VM. To repeat the boots, install [the PCP-OS Research fixture](../../pcpos/README.md) and its dependencies. In a private checkout, run the following command with the lab root that contains the VM and QEMU directories.

```powershell
python -B -O tests/x64_guest.py --work PATH_TO_LAB
```

## Execution and encoding

[The execution tests](../../tests/x64.py) ran on an Intel Core i5-10210U under Windows x64. Each example was assembled as a raw body and a COFF object. The tests checked the entire object layout including zero relocations, compared the bytes at the linked DLL export with the raw body and compared the raw body with Clang 15.0.1 using an explicit expansion of the three exits. Another 36 source cases covered register pairs and condition encodings without executing them.

| Function | Instruction bytes including exits | Native calls | Oracle |
|---|---:|---:|---|
| [credit](examples/credit.emx) | 43 | 55,512 | Reject invalid balance first, then cap the unbounded sum |
| [reserve](examples/reserve.emx) | 46 | 85,665 | Clear the lowest one bit, preserving zero |
| [sum](examples/sum.emx) | 31 | 1,331 | Return 33 if the mathematical sum exceeds the u64 range |

Each call checked the status, result word and two surrounding words. The first two [existing images](../../examples/direct/README.md) also ran with sufficient budget and were checked against their complete original result contracts. The shared comparison covers status and successful value. On a failure, the old result contains zero and the native caller retains its previous word. The native procedure does not return a bytecode offset or a step counter. There is no per-call budget parameter.

[The checker tests](../../tests/x64_check.py) passed 616,913 cases at each edge of a non-executable buffer between inaccessible pages, plus 22 invalid lengths and 129 null checks. The cases cover register initialization, ModRM fields, prefixes, short jump targets, truncations and changes to each exit byte. Only the checker runs in that test. Candidate bytes remain data. These observations do not establish verifier correctness on every possible input.

## Mathematical check

[The bit-vector test](../../tests/x64_proof.py) decodes the three raw files with Capstone. It models the selected instructions, explicit failure paths and the fixed final stores in Z3. The specification uses 66-bit arithmetic for sums so that a wrapped implementation cannot pass by construction. For each example the solver found no input or prior output word that violated the modeled contract. This result assumes the decoder, flag model, calling assumptions and solver. It is not a formal refinement of the assembler, hardware or Windows loader.

A single changed condition in credit, `cmovb` in place of `cmova`, is structurally legal. The checker accepted that variant and the mathematical check found a counterexample. The variant was never called. With balance 10, increment 4 and ceiling 18, the incorrect comparison would return 18 instead of 14.

## Guest observations

The [guest driver](../../tests/x64_guest.py) pins the raw routine digests and verifies that the same payload occurs exactly once in both executable files. The [fixture](guest.inc) supplies Windows-compatible register arguments, calls the three leaves directly, and checks the full return statuses and output words before reporting one character per call.

| QEMU environment | Nine expected results | Deliberately wrong expectation on call 3 |
|---|---|---|
| PCP-OS Research | `EMX efeR0ecOO`, application exit 0 | `EMX ef.......`, application exit 1 |
| After UEFI boot services exit | `XEMX efeR0ecOO`, emulator exit 33 | `XEMX ef.......`, emulator exit 35 |

The leading X marks the firmware handoff. Lowercase hex characters show the low result digits. R marks a rejected balance and O marks arithmetic overflow. The failure control changes an expected value while keeping the functions identical. The emulator's exit codes are fixture conventions. [Normal receipt](../../evidence/x64/emx_calls.json) · [Failure control](../../evidence/x64/emx_wrong.json)

Both guests used disposable, offline virtual machines with the same QEMU x86-64 emulation and host. This checks two caller environments. Physical firmware, other processors, cross-architecture portability, timing, fault handling and whole-application migration remain untested.
