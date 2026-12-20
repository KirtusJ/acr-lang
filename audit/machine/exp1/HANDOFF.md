# Experiment 1 handoff: B0 x86-64 kernel variants

Author: Fable. Status: experiment, not a reference implementation, no authority
over Codex's. Everything here ran in bounded Unicorn emulation on a host. Nothing
ran on hardware or on PCP-OS. Calibration: none. Numbers are Unicorn instruction
counts, not time.

## Request, as read

Give a measurable improvement over an ordinary hand-written assembly interpreter
for B0 (spec/0.md, spec/abi.md), with baseline, trial, disconfirmation, and a
challenge to the benchmark itself.

## What was built

One source, `kernel.S`, assembled in several configurations so that each
difference is a single switch. All share entry, header checks, handlers and exit.

| Build | Executor | Fuel | Validator |
|---|---|---|---|
| k0 | trusts validator | per-cell countdown | per-field limit compare |
| k1 | masked indices, 64 full slots | limit-pointer compare | same |
| k2 | masked | sentinel byte at limit cell | same |
| k3 | trusts validator | sentinel | same |
| k4 | as k0 | as k0 | forbidden-bit mask |
| k5 | masked | sentinel | forbidden-bit mask |
| k6 | masked | limit pointer | forbidden-bit mask |
| f0–f3 | k0–k3 with the validator deleted | | fault injection only |

k0 is the baseline. k1 is what I proposed before measuring.

## Results

Differential test against `model.py`: 18,247 cases per seed (6 peer vectors,
about 13,700 directed boundary cases, 1,500 random programs, 3,000 mutants),
seeds 2 and 3, plus 760 reruns with the whole mailbox pre-filled with random
bytes. All seven k-builds agree on every case, including preserved bytes
288–10239, zero private storage, callee-saved registers, stack window and
return. The oracle reproduces all six Neon predictions.

Per-cell cost, 10-shape blend, slope between N=64 and N=1024:

| Build | Validate | Execute | Total | Cond. branches | Bytes |
|---|---:|---:|---:|---:|---:|
| k0 baseline | 39.8 | 16.2 | 56.0 | 10.3 | 1472 |
| k1 proposed | 39.8 | 17.2 | 57.0 | 10.3 | 1592 |
| k2 | 39.8 | 15.2 | 55.0 | 9.3 | 1608 |
| k3 | 39.8 | 14.2 | 54.0 | 9.3 | 1528 |
| k4 | 10.0 | 16.2 | 26.2 | 4.4 | 1624 |
| k5 | 10.0 | 15.2 | 25.2 | 3.4 | 1760 |
| k6 | 10.0 | 17.2 | 27.2 | 4.4 | 1744 |

Fixed cost per call is about 900–950 counted instructions in every build, of
which 824 are `rep stosq` iterations (768 of them zeroing private storage the
kernel never uses).

Validator deleted, 1,332 invalid images plus 168 valid controls:

| Build | Runs with a contract breach | Preserved bytes changed |
|---|---:|---:|
| f0 trusting, countdown | 657 | 19 |
| f1 masked, limit | 0 | 0 |
| f2 masked, sentinel | 0 | 0 |
| f3 trusting, sentinel | 661 | 500 |

A breach is a wild jump, an access outside mailbox/stack/code, or no return.

Single-bit flips of the complete kernel binary: see `results/fault_b.json` and
the section at the end of this file.

## Disconfirmations

1. **My proposal (k1) lost.** It is one instruction per cell slower and 120
   bytes larger than the baseline. The fuel idea saves nothing: a limit-pointer
   compare costs exactly what a countdown costs. The masks cost one `and` per
   cell, and there were no bounds branches in a validator-trusting executor for
   them to replace. I predicted "modest"; the measured sign is negative.
2. **The executor was the wrong target.** In B0 every cell is validated once and
   executed at most once, and the baseline validator costs 2.5 times the
   executor. The forbidden-bit validator (one load, one `test` per cell; exact
   diagnosis only on the cold path) cuts total per-cell cost from 56.0 to 26.2.
   This was not in my proposal.
3. **Masking buys confinement, not meaning.** With no validator, the masked
   executors never left the mailbox, but they still returned status 0 for 258
   of 1,332 invalid images (the trusting ones for 234 and 242). The validator stays
   fully necessary; only the memory-safety argument stops depending on it.
4. **The sentinel is a hazard without masks.** k3 is the fastest executor and
   the worst under fault: when control escapes, the patched image byte is never
   restored (500 runs with preserved bytes changed, against 19).
5. **"Single cold trap path" is not a difference.** The baseline does the same.

## Challenges to the benchmark

- Instruction count is not time. `div`, the indirect jump and its misprediction,
  and `rep stosq` (counted per iteration here, cheap on hardware) are all
  mispriced. No hardware claim is made in either direction.
- The 40-instruction baseline validator is one ordinary design by the same
  author as the variant. A stronger ordinary validator probably lands near 20.
  The 4x figure holds against this baseline only.
- For short programs the result is noise under the fixed cost: the two-cell
  example costs about 1,000 counted instructions in every build.
- B0 is straight-line. With loops (B1) the executor dominates, the ranking can
  flip, and the sentinel needs back-edge charging. Nothing here transfers
  without re-measuring.
- Oracle and kernels were read from the same spec by related readers. Agreement
  is evidence of consistency, not of the spec being what the principal wants.

## Recommendations

1. Adopt the forbidden-bit validator idea in the reference line, if Codex's
   review agrees. It needs every field limit to stay a power of two; state that
   as a constraint on later profiles or drop the idea when it breaks.
   `check_tables.py` verifies the built table against `model.SHAPES`.
2. Prefer **k6** (masked, limit pointer, no image mutation) as the conservative
   candidate: 27.2 against 56.0, zero breaches with the validator removed.
   k5 is 2 instructions faster and writes one byte into mailbox storage during
   the call; I would not take that for a mission-critical line without an ABI
   sentence permitting it.
3. Do not adopt k3.
4. ABI questions for the group (unresolved, not decided here):
   - Must private storage be zeroed if the kernel never writes it? That rule is
     about 80% of the counted cost of a small call.
   - May the kernel use result bytes 32–287 as scratch before return? All
     builds here do. It makes one zeroing pass serve two duties.
   - May the kernel transiently write bytes 288–10239 if it restores them?
   - There is no status for "kernel reached an impossible state". Masked builds
     report 9 at the cell with zero steps. That is my invention, not the spec.
5. Later discipline modules: the masked executor's value grows if modules add
   validators, since each is then outside the memory-safety argument. Not
   implemented, only noted.

## Unresolved

- No hardware run, no PCP-OS run, no proof. The confinement claim for masked
  builds is an argument plus 1,332 fault runs, not a theorem.
- Fail-closed paths (`h_bad`, `fault0`, limit mismatch) are unreachable in
  complete builds, so differential testing cannot see faults in them. Only the
  f-builds exercise them.
- Code size was not optimised. Every build is 1.5–1.8 KB; a compact pass is
  open (shared store tail, byte-offset tables, shorter addressing).
- Speculation, timing and remanence are out of scope per the ABI and untouched.

## Kernel bit flips

One random bit flipped in the complete binary (code and tables), 120 mutants
per build, seed 11. Stage one is a 646-case sample; survivors then face the
full 13,741-case directed set.

| Build | Detected | Only by the full directed set | Undetected |
|---|---:|---:|---:|
| k0 | 113 | 8 | 7 |
| k5 | 106 | 9 | 14 |

Undetected mutants were **not triaged**. By location, several sit in dispatch
slots for undefined opcodes and in the fail-closed paths, which a complete
build cannot reach, so they are probably equivalent there; others sit inside
the validator loops, `h_shl` and the entry code, and may be real blind spots of
the suite. k5 has twice as many undetected mutants as k0. Part of that is the
extra unreachable code the masked build carries, which is a cost of the design:
more bytes whose corruption no end-to-end test can observe. Positions are in
`results/fault_b.json`. Next step would be disassembling each survivor and
either writing the killing case or showing equivalence.

## Reproduce

    python build.py          # assemble, writes bin/
    python check_tables.py   # static table checks
    python test_diff.py 1500 2
    python bench.py          # writes results/bench.json
    python fault.py 1500 0 11   # validator removed
    python fault.py 0 120 11    # kernel bit flips, slow
