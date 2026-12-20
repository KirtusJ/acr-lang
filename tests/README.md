# Verification guide

The [native x86-64 checks](../native/x64/verification.md) cover emitted instructions and the link boundary. The engine checks below apply to the existing binary profiles.

Run the examples from the repository root in a fresh checkout. Use trusted build tools. A local build can exercise the engine and compare recorded replies without a network or an installed guest.

For numerical work, use the comparison, fault injection and Lean checks for [exact accumulation](../mathematics/README.md#verification) and [single rounding](../mathematics/round32.md#verification-and-limits).

See [desktop verification](desktop/README.md) for the Folio CLI, graphical interface, service contract and virtual printer. The [Puffin checks](../ai/puffin/README.md) compare binary score processing to an independent numerical sort.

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

## Application checks

After the Windows build, use PowerShell 7.2+ to run [AI proposals](proposals.ps1), [planar work](work.ps1) and [artifact verification](artifacts.ps1). The optional [Rook calculator comparison](calculator.ps1) requires the separately supplied image named in [Science](../science/README.md). The tests exercise different claims. A successful signature does not lower the requirements for validation or a correct answer.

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
python -O tests/fold.py
python -O tests/sequence.py --full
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

### Replaying the seven B7 captures

Run `python -O tests/receipt7.py` for a local check using the executable specification. It regenerates the 283 replies, including every call on the 1 MiB flow input. It checks the recorded digests and the numerical summaries but does not rebuild an executable or repeat the expanded numerical trials. The calculation can take several minutes. The record includes the launch and completion lines and the digest of each serial log. Full serial logs stay with the machine running a live test.

To compare a local build and actual [PCP-OS boots](../pcpos/README.md), use the b7 checkout, the same Rust, LLVM and Lean toolchains as the records and the build commands above. Replace `WORK` with the local guest directory. The last command also checks the seven new serial logs, matching executable identities and the local numerical reports. A different toolchain may produce a different binary even when the replies agree.

```text
python -O tests/develop.py --work WORK
python -O tests/source.py --work WORK
python -O tests/reference.py --work WORK
python -O tests/flow.py --work WORK
python -O tests/dot32.py --full --work WORK
python -O tests/dot_proof.py
python -O tests/dot_mutations.py
python -O tests/receipt7.py --live
```

### Replaying the three B8 captures

Run `python -O tests/receipt8.py` to recompute 177 replies from the executable specification, including all calls that process the file of 131,075 pairs. This calculation can take several minutes. It also checks 16 changes to the rounding program, source identities for the proof records, numerical coverage and 22 rejected changes to the guest records. It does not run the entire native test matrix.

For a live comparison, complete the Windows build, configure [Rust](../rust/README.md) and [Lean](../proof/README.md), and install Unicorn and pyelftools in the Python environment used by the tests. Start each command only after its predecessor exits successfully. The helpers share build products. Replace `WORK` with your [PCP-OS lab](../pcpos/README.md) directory.

```powershell
.\cmd\tree.cmd
python -O tests/tree.py --measured
python -O tests/saturate.py
python -O tests/reference.py --work WORK
python -O tests/fold.py --work WORK
python -O tests/fold_context.py
python -O tests/round32.py --full --work WORK
python -O tests/fold_proof.py
python -O tests/round_faults.py
python -O tests/round_proof.py
python -O tests/sequence.py --full
python -O tests/receipt8.py --live
```

The live check compares the local binaries with those recorded, including the independently compiled Rust evaluator. It accepts variability in guest timing messages and verifies the local serial digest against the corresponding local report. Investigate any executable mismatch even if every answer agrees.

## Programs that produce programs

Use `python -O tests/receipt9.py` for an offline comparison of 180 recorded replies and nine budget witnesses. For a fresh run, follow the [packer verification instructions](../library/packer/verification.md). These include both the native-versus-Rust comparisons and the steps to generate new guest observations. The archived evidence does not substitute for a local build.
