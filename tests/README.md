# Verification guide

Run the examples from the repository root in a fresh checkout. Use trusted build tools. A local build can exercise the engine and compare recorded replies without a network or an installed guest.

## Minimal Windows x64 check

Install Python 3.11 or later, Clang and LLD. The command-line build uses LLVM's assembler and linker. The test build also creates the native library used by the Windows tests. Stop after a failing command.

```powershell
.\cmd\build.cmd
python -O tools/build.py
python -O tests/cli.py
python -O tests/empdev.py
python -O tests/direct.py
python -O tests/direct_apps.py
python -O tests/receipt4.py
```

The programs under `examples` run without Python. The tests use it for fixture construction, comparisons and process control. The [wire contract](../spec/0.md) defines every returned byte, including error precedence and unused space. A successful return can still violate the intended application contract.

## Select a property

| Property | Test | Limit |
|---|---|---|
| Header, operands and structural rejection | [Validators](validators.py) and [structured cases](structured_check.py) | Finite mutations leave possible combinations untested |
| Instruction behavior and private memory | [ISA checks](isa_check.py), [native checks](native_check.py) | Emulation and guards rely on a trusted caller |
| Three implementations of the profiles | [Full wire comparison](reference.py) | Shared reading of the specification can hide a common mistake |
| Application invariants | [Arithmetic](direct.py), [byte transforms](direct_apps.py), [policy](policy.py) | Each oracle has its own domain |
| Producing code and accepting a template | [Construction](construct.py), [Lean](../proof/README.md) | A matching parameter does not authorize its use |
| Repeated calls and final publication | [Two-stage processing](flow.py), [state carry](tally.py) | Output depends on the owner preserving the correct state |
| Real execution environment | [Guest drivers](../pcpos/README.md), [virtual firmware](../kernel/README.md) | The host controls the emulator and observation |
| Measurements | [Benchmarks](../bench/README.md) | Timing varies with workload, hardware and placement |

### Rust and multi-stage calls

Install the [Rust prerequisites](../rust/README.md). Run each command separately after the two build commands above.

```text
python -O tests/reference.py
python -O bench/authorship/grade.py
python -O tests/flow.py
```

The [reference evaluator](../reference/README.md) is an implementation of the binary specification in its own right. The [Rust binding](../rust/README.md) calls the assembly engine. A test of the binding alone would exercise the same implementation twice.

### Lean

Use Lean 4.19.0 for [the checked statements](../proof/README.md). The two drivers run negative controls and inspect the reported assumptions.

```text
python -O tests/lean.py
python -O tests/lean6.py
```

## Interpreting records

The [evidence directory](../evidence/README.md) groups measurements by fixture identity. The numeric suffix of a receipt script identifies the corresponding set of artifacts. Comparing a stored record with a prediction, rebuilding an executable and starting a fresh guest are three distinct checks. A match is useful for detecting a regression. It does not authenticate who ran a program or prove the absence of other failures.

The x86-64 engine trusts memory mapping, alignment, stable exclusive ownership, calling convention and correct execution by the processor. Validation consumes work even at zero budget. No test supplies a bound on elapsed time, a general proof of assembly refinement, a fault-tolerance guarantee or deployment certification.
