<h1 align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="brand/emperor-dark.svg">
    <img src="brand/emperor.svg" width="380" alt="Emperor">
  </picture>
</h1>

<p align="center">Checked x86-64 assembly for bounded integer functions.</p>

<p align="center">
  <a href="native/x64/README.md">Native quick start</a> ·
  <a href="native/x64/contract.md">Instruction contract</a> ·
  <a href="desktop/concurrency/README.md">Concurrency on Windows</a> ·
  <a href="docs/quickstart.md">Core quick start</a> ·
  <a href="docs/README.md">Documentation</a> ·
  <a href="scripting/README.md">Host interfaces</a> ·
  <a href="apps/folio/README.md">Folio PDF</a> ·
  <a href="systems/rook/README.md">Emperor OS</a> ·
  <a href="examples/README.md">Programs</a> ·
  <a href="spec/README.md">Specification</a> ·
  <a href="ai/README.md">AI integration</a> ·
  <a href="cryptography/README.md">Cryptography</a> ·
  <a href="mathematics/README.md">Mathematics</a> ·
  <a href="science/README.md">Science</a> ·
  <a href="rust/README.md">Rust</a> ·
  <a href="proof/README.md">Lean</a> ·
  <a href="bench/README.md">Benchmarks</a> ·
  <a href="tests/README.md">Verification</a>
</p>

**[Emperor x86-64](native/x64/README.md)** is an experimental, machine-first assembly language. Its primary program form is a short sequence of x86-64 instructions. A producer can supply bytes directly or use the optional text assembler. The checker enforces register initialization, checked unsigned arithmetic and fixed exits. Applications call the resulting functions through the Windows x64 ABI.

```powershell
.\native\x64\build.cmd
.\out\emx.exe pack out\accounts.dll credit native\x64\examples\credit.bin
.\out\emx.exe verify out\accounts.dll
```

Building `emx.exe` from source takes Clang and LLD. Once built, the tool writes a [Windows DLL](native/x64/library.md) on its own. Choose a new output name. The DLL needs no Emperor runtime. See the [calling example](native/x64/README.md#call-it-from-an-existing-language), [checks](native/x64/verification.md) and [comparison with optimized C](bench/x64/README.md). The default contract writes one private result. The [shared contract](native/x64/concurrency.md) can conditionally replace one aligned word.

The [Windows application](desktop/concurrency/README.md) compares private totals, shared updates, batching and a managed reference. The same 46-byte shared function also runs in two [offline guest fixtures](native/x64/verification.md#shared-updates). [Measurements](bench/x64/concurrency.md) separate contention from the cost of crossing the managed boundary.

### Applications

The [Folio workspace](apps/folio/README.md) uses six native functions for page and zoom changes and one to check the display cache budget. The [desktop measurements](bench/x64/folio/README.md) distinguish the cost of a session action from the time to display the page.

[Emperor OS](systems/rook/README.md) boots a scheduler or a scientific calculator in QEMU. Both check native code at startup, use an atomic operation to reserve a message slot and cross-check counters against Core. The calculator also checks exact addition. Each guest uses one virtual CPU.

## Existing binary programs

The portable instruction profiles and applications below still use the Emperor engine. The [AI interface](ai/README.md) takes instruction bytes from a model. The caller sets the task, permissions and limits, checks the produced image and verifies the result. [Two working examples](ai/submissions/) run offline.

**Emperor Core** defines two binary instruction profiles. An Emperor program is a sequence of bytes in an `.emp` file. The engine validates the whole image before running it. Each invocation has a step budget. Checked arithmetic, bounded memory and staged output make failures observable. A program can still be valid and compute the wrong answer.

**Host bindings** connect these binary images to files, events and devices. [Compare two Puffin checkpoints](ai/puffin/README.md) using the file runner, or [edit and print PDFs in Folio](apps/folio/README.md) with the Windows desktop host. Both use Core directly. The [binding guide](scripting/README.md) follows one unchanged program across the boundary.

**Experimental.** Engine size varies by implementation and build. The x86-64 interface uses a 16 KiB caller-owned mailbox. The engine has run on Windows x64, under PCP-OS and after UEFI handoff in QEMU. No version is qualified for safety-critical deployment.

## Getting started

Use [the quick start](docs/quickstart.md) to build a runner, sort a binary input and check a controlled failure. Continue with [binary authoring](docs/authoring.md), [AI and Puffin](docs/integration.md) or [the full guide](docs/README.md).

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

## Program limits

One call accepts up to 256 input bytes. Profile 0 has straight-line arithmetic. Profile 1 adds bounded control, private scratch and up to 256 bytes of staged output. [A streaming example](examples/flow/README.md) processes a 1 MiB file without giving the program direct access to files or memory addresses. A caller must own the state, check the interfaces and [budget the complete job](spec/composition.md).

## What runs where

| Path | What it does | Start here |
|---|---|---|
| Engine | Validates and executes a binary in private working memory | [Assembly](engine/compact.s) · [ABI](spec/abi.md) · [Optional dispatch tree](bench/dispatch.md) |
| Programs | Allocates slots, updates balances, sorts bytes and schedules jobs | [Examples](examples/README.md) |
| Library | Provides checked binary routines and a stateful stream consumer | [Library](library/README.md) · [Streams](library/stream/README.md) |
| Program construction | Builds a program from fixed templates or a binary recipe | [Recipe packer](library/packer/README.md) · [Adder](examples/construct/README.md) · [Binary tools](examples/develop/README.md) |
| Files | Runs two stages over a file with one budget and a final publication check | [File adapter](cmd/empflow.md) · [Worked example](examples/flow/README.md) |
| Fixed-width records | Folds a file into checked state and a final scalar | [File driver](cmd/empfold.md) · [Sequence gaps](examples/sequence/README.md) · [Numerical input](mathematics/pairs.bin) |
| AI integration | Validates machine-authored instruction proposals for two unsigned tasks | [Contract](ai/README.md) · [Schema](ai/request.schema.json) · [Tests](tests/proposals.ps1) |
| Puffin | Compares the two highest token scores from each of two model checkpoints | [CPU inference and binary replay](ai/puffin/README.md) |
| Emperor scripting | Binds unchanged images to a host and checks their data flow | [Guide](scripting/README.md) · [Binary inspection](scripting/audit.md) |
| Document creation | Typesets text, places RGB images and reads the resulting PDF in Emperor | [Folio Press](apps/folio/press/README.md) · [Streaming runner](cmd/empstream.md) |
| Virtual machines | Boot the scheduler or the calculator in QEMU | [Rook and Rook Scientific](systems/rook/README.md) |
| Desktop | Edits PDF documents through a CLI and graphical window | [Folio](apps/folio/README.md) · [Desktop ABI](desktop/README.md) |
| Emperor Cryptography | Verifies signed artifacts with a caller-provisioned public key on the host | [Interface and limits](cryptography/README.md) |
| Emperor Mathematics | Accumulates finite binary32 products exactly and rounds once on request | [Exact sum](mathematics/README.md) · [Rounding](mathematics/round32.md) · [Cancellation input](mathematics/cancellation.bin) |
| Emperor Science | Interprets force and displacement in a common frame | [Work in joules](science/README.md) |
| Rust evaluator | Interprets both profiles independently in safe Rust | [Reference implementation](reference/README.md) |
| Rust caller | Borrows a result from caller-owned storage without an allocator | [Desktop demo](rust/README.md) · [Interface](rust/lib.rs) |
| Lean | Checks selected byte-level contracts and opcode routing | [Integer square root](proof/IntegerRoot.lean) · [Bit selection](proof/Claim.lean) · [Construction](proof/ConstructClaim.lean) · [x86-64 dispatch](proof/Dispatch.lean) · [Replay](proof/README.md) |
| PCP-OS | Runs binaries in a disposable guest and captures their replies | [Guest setup](pcpos/README.md) |
| Firmware | Runs a cooperative scheduler after UEFI handoff in QEMU | [Virtual machine test](kernel/README.md) |
| Verification | Checks program behavior, implementation agreement and selected mathematical statements | [Test guide](tests/README.md) · [Evidence index](evidence/README.md) |

## Project

Emperor is named for the emperor penguin. [Adversarial Claim Review](https://github.com/KirtusJ/acr-protocol) is an independent review protocol. The [scope guide](spec/scope.md) distinguishes its rules and modules from software that implements them, from Emperor Core, Emperor Mathematics, Emperor Science and Emperor Cryptography.

By **Kirtus Justus** · [MIT License](LICENSE) · [Acknowledgements](ACKNOWLEDGEMENTS.md)
