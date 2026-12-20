# Rust integration

This optional crate calls the same [Emperor engine](../engine/compact.s) as the native runner. It uses Rust core without an allocator. A program is a byte slice. Rust never treats those bytes as a native function. A caller can use the crate as a path dependency with the name `emperor-abi`. Cargo does not select or download an engine.

## Run the desktop example

On Windows x64 with `rustc`, `clang` and `lld` on the path, run from the repository root.

```powershell
.\rust\demo.cmd
.\out\demo.exe
```

The build already runs the demo once. [The example](demo.rs) checks two invocations before printing this line.

```text
reserve.emp   0xa0 -> 0x80   budget 6 -> trap 32 at byte 64
```

The first call clears the lowest set bit of 160. The second supplies zero with insufficient budget. A host looking only at the scalar would miss this failure. The example uses a single workspace in static memory and assumes synchronous standard output. It exits 1 on an unexpected result, 2 on output failure and 3 on panic.

## Calling convention

```rust
use emperor_abi::{Workspace, Error, Fault};

fn evaluate(work: &mut Workspace, program: &[u8], mask: u64)
    -> Result<Result<u64, Fault>, Error>
{
    let reply = work.run(program, &mask.to_le_bytes(), 7)?;
    Ok(reply.result().map(|(value, _)| value))
}
```

The inner result distinguishes a machine failure from a returned value. The outer result represents a host length beyond u32 or a reply that violates selected consistency checks. The [implementation](lib.rs) checks the output length before slicing and exposes the full frame, steps and cost bound. These checks do not prove semantic correctness. For a profile-1 application inspect both returned fields and its application-level status. A successful return alone authorizes no action.

The 16 KiB workspace is caller-owned. Allow room for it and stack frames, or provide exclusive static storage. Rust requires a mutable borrow during the call. Output borrows the workspace until its last use. Copy any bytes needed for an outstanding device operation to independently owned storage before reuse. The engine clears private scratch. The caller's request and result can remain in memory. Avoid passing secrets.

## Linking

Assemble `engine/compact.s` from the repository root for the same x86-64 object format and link the object defining `emp_run` into the final executable. For Windows COFF pass `-Wa,-defsym,EMP_COFF=1` to Clang so it emits the frame description. The [Windows driver](demo.cmd) and [guest build](../tools/rust_build.py) illustrate both formats. Use a trusted static link. A mismatched or interposed native callee can violate Rust safety before a reply is examined. The caller uses the explicit [win64 convention](https://doc.rust-lang.org/reference/items/external-blocks.html#abi), including on [x86_64-unknown-none](https://doc.rust-lang.org/rustc/platform-support/x86_64-unknown-none.html), whose default C convention differs. It assumes the [machine ABI](../spec/abi.md), sufficient stack, ordinary RAM, exclusive access and a non-unwinding callee. The library provides no interrupt or DMA synchronization.

The Windows test executable and DLL supply [three memory operations](win-mem.s) normally provided by another runtime. The guest uses Rust compiler builtins. Check the chosen final link when changing compiler versions. Cargo type checks alone do not exercise the foreign function. See the [test guide](../tests/README.md) for coverage and limitations.
