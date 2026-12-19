# Standalone Rust evaluator

[lib.rs](lib.rs) implements profiles 0 and 1 with safe, allocation-free Rust. It is independent of the [assembly binding](../rust/README.md). There is no link to the Emperor engine here. The normal assembly runner has no Rust dependency.

```rust
pub fn run(image: &[u8], input: &[u8], budget: u32) -> [u8; 288]
```

The result follows the [wire format](../spec/abi.md). The function uses the slice lengths for diagnostics. It builds a table of control transfers in one pass. Each of 1,024 entries is a 16-bit cell index. The execution pass has separate stacks and scratch storage, so hosts must budget their own stack. The code forbids unsafe Rust in the evaluator. Bounds checks and indexing still depend on invariants established by the validator. No proof of panic freedom is claimed.

## Cell decoding

The evaluator accesses a single eight-byte window for each instruction. Validation must establish a complete cell at that offset. The window changes the bounds checks a compiler can eliminate and preserves safe indexing. The [comparison](https://github.com/KirtusJ/emperor-lang/tree/31aff5f/audit/rust) covers index arithmetic, malformed images and emulated instruction counts at selected optimization levels. The counts describe those builds. Measure elapsed time on the deployment target separately.

## Test boundaries

The evaluator was implemented from the two normative profiles and the interface requirements, without consulting the assembly or test suite. Both evaluators can still share a misreading of the specification.

- The [test bridge](adapter.rs) uses unsafe code for foreign pointers. A panic stops the test. Windows links memory helpers and the documented [stack probe](https://learn.microsoft.com/en-us/windows/win32/devnotes/-win32-__chkstk). The import library resolves it through KernelBase and preserves [x64 stack probing](https://learn.microsoft.com/en-us/cpp/build/prolog-and-epilog).
- The guest links only its test bridge, Rust support and the existing [request and printer stub](../pcpos/rust.s). A matching result compares the freestanding target to the host, with the same compiler family and emulator in the trust chain.
- [Replay](../tests/reference.py) compares complete result bytes against the assembly engine and the Python model. It also checks hand-predicted records where available. Recorded tests found 9,847 agreements, including every defined diagnostic, and 38 PCP-OS comparisons. Cases share generators. They do not estimate a failure rate for arbitrary programs.

For a library build use `rustc --edition=2021 --crate-name emp_reference --crate-type rlib reference/lib.rs`. For the Windows and freestanding tests, follow the [Rust toolchain setup](../rust/README.md), run `python -O tools/build.py`, then `python -O tests/reference.py`. To boot, append `--work PCP_LAB_ROOT` to the last command. Run it separately from tests that also write `out/rust.stream`.
