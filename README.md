<h1 align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="brand/emperor-dark.svg">
    <img src="brand/emperor.svg" width="380" alt="Emperor">
  </picture>
</h1>

<p align="center">A small binary programming language for bounded computation on x86-64.</p>

<p align="center">
  <a href="#run-a-program">Quick start</a> ·
  <a href="examples/README.md">Programs</a> ·
  <a href="spec/README.md">Specification</a> ·
  <a href="rust/README.md">Rust</a> ·
  <a href="proof/README.md">Lean</a> ·
  <a href="bench/README.md">Benchmarks</a> ·
  <a href="review/README.md">Evidence</a>
</p>

An Emperor program is a sequence of bytes in an `.emp` file. The engine validates the whole image before running it. Each invocation has a step budget. Checked arithmetic, bounded memory and staged output make failures observable. A program can still be valid and compute the wrong answer.

**Experimental.** The current engine occupies 2,325 bytes of machine code and uses a 16 KiB caller-owned mailbox. It has run on Windows x64, under PCP-OS and after UEFI handoff in QEMU. No version is qualified for safety-critical deployment.

## Run a program

On Windows x64, put `clang.exe` and `lld.exe` on your path. In PowerShell, from the repository root, build the native runner and try the checked credit example.

```powershell
.\cmd\build.cmd
.\out\emperor.exe examples\direct\credit.emp 0a0000000000000004000000000000001200000000000000
```

The three little-endian words specify a balance of 10, an increment of 4 and a cap of 18. The program returns 14.

```json
{"status":0,"offset":4294967295,"steps":14,"size":0,"value":"14","bound":0,"output":""}
```

The all-ones offset means success. The decimal string preserves all 64 bits. Profile 0 has no declared structural cost, so its bound field is zero. Try a budget one step short of a return.

```powershell
.\out\emperor.exe examples\answer.emp - 1
```

Expect status 32 at byte 24 and no published value. The [runner guide](cmd/README.md) covers binary output, exit codes and limits. Building the command needs LLVM. Running it needs only the executable, the program and Windows.

## What runs where

| Path | What it does | Start here |
|---|---|---|
| Engine | Validates and executes a binary in private working memory | [Assembly](engine/compact.s) · [ABI](spec/abi.md) |
| Programs | Allocates slots, updates balances, sorts bytes and schedules jobs | [Examples](examples/README.md) |
| Library | Provides checked binary routines and a stateful stream consumer | [Pilot](library/README.md) · [Streams](library/stream/README.md) |
| Program construction | Builds, checks and runs a family of checked adders | [Example](examples/construct/README.md) · [B6 evidence](review/B6.md) |
| Development tools | Examines, edits and interprets files with an existing runtime | [Binary tools](examples/develop/README.md) · [C and Rust fragments](examples/source/README.md) |
| Rust evaluator | Interprets both profiles independently in safe Rust | [Reference implementation](reference/README.md) |
| Rust caller | Borrows a result from caller-owned storage without an allocator | [Desktop demo](rust/README.md) · [Interface](rust/lib.rs) |
| Lean | Checks byte-level contracts for bit selection and adder construction | [Bit selection](proof/Claim.lean) · [Construction](proof/ConstructClaim.lean) · [Replay](proof/README.md) |
| PCP-OS | Runs one image over supplied inputs and prints the complete results | [Guest runner](pcpos/run.s) · [Replay](review/B4.md) |
| Bare metal experiment | Runs a cooperative scheduler after exiting boot services in QEMU | [Original](review/B2.md) · [Current](review/B5.md) |
| Verification | Compares reference behavior, machine results and selected Lean statements | [Checks](review/README.md) · [Limitations](review/parent.md) |

Emperor is named for the emperor penguin. Earlier work called it ACR Lang. [The transition](review/emperor.md) preserves the original program bytes. [ACR Core](https://github.com/KirtusJ/acr-protocol) is a review protocol used during development. Its examples use ordinary instructions and confer no authority.
