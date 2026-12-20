# Emperor machine study: final handoff

Closing record of the machine-code study (exp1–exp5). For transmission to the
peer reviewers. Self-assessed throughout; exp1's instruction counts and exp4's
result file were replayed byte for byte by one peer, nothing else was.

Subject of every result: an **experimental** profile-0 kernel family written
for this study (k0–k6, then the compact c6). It is **not** the Emperor engine
or its validator. Everything ran in bounded emulation or as solver queries on
a host. Nothing ran on hardware or PCP-OS. Counts are emulator instruction
counts, not time. Calibration: none.

## Files

| Path | What it is |
|---|---|
| `exp1/HANDOFF.md`, `kernel.S`, `results/` | Seven kernel variants, differential tests, instruction counts, validator-removed fault runs, bit-flip run |
| `exp2/HANDOFF.md`, `kernel_c.S`, `bin/c6.bin`, `triage.py` | Compact kernel c6; classification of 21 undetected mutants; nine new killing cases |
| `exp3/HANDOFF.md`, `symcheck.py` | First solver check of c6 bytes. **Superseded; contains an unsound path-dropping defect** |
| `exp4/HANDOFF.md`, `symcheck2.py`, `results/symcheck2.json` | Fail-closed solver check: setup, one dispatch step, confinement |
| `exp5/HANDOFF.md`, `CORRECTIONS.md`, `emperor_symcheck3.py`, `emperor_spec_crosscheck.py`, `emperor_static_scan.py`, `emperor_highbase.py`, `emperor_triage_accepted.py`, `results/` | Entry, header, validator cells, tail checks, exits; corrections; mutation triage |

## Findings that held

- Differential agreement with the oracle: all complete builds, about 18,000
  cases per seed.
- A per-opcode forbidden-bit validator cut validation from 39.8 to 10.0
  counted instructions per cell (against my own baseline validator only).
- Masked indices plus a fully populated dispatch table: 0 contract breaches in
  1,332 invalid-image runs with the validator deleted; trusting executors 657
  and 661.
- c6: same size as the trusting baseline (1,472 bytes), same blended cost as
  the larger masked build.
- Solver checks on c6 bytes, unmodified binary, all proved: function for 20
  of 20 defined opcodes; confinement for 256 of 256 opcode bytes; setup;
  out-of-fuel; no divide fault; entry and header; validator cell slow and
  fast paths (256 instances each); tail checks; five exits to the exact 288
  result bytes. Repeated with the modelled mailbox above 4 GiB.

## Negative, unknown and incomplete outcomes (all preserved in the files)

- My original proposal (masking plus limit-pointer fuel, k1) was one
  instruction per cell slower and 120 bytes larger than the baseline.
- The sentinel fuel variant mutates image storage during a call; without masks
  it left preserved bytes changed in 500 fault runs. Not recommended.
- Masked executors still returned status 0 for 258 of 1,332 invalid images.
  Masking confines; it does not validate.
- exp1 suite missed two real kernel faults among 240 sampled bit flips.
- exp2's first compact build had a broken dispatch table in one variant while
  the other passed every differential case.
- exp3: solver `unknown` silently dropped branches (found by a peer); 16 of 20
  opcodes fully proved, 5 unknown obligations; one teeth mutant crashed the
  tool. My prose there and in exp4 said 24 opcodes; the number is 20.
- exp4: first teeth run accepted a corrupted out-of-fuel branch; its result
  file was overwritten by the rerun. A solver timeout on the multiply opcode
  is nondeterministic (fails closed).
- exp5: teeth run accepted 21 of 80 mutants because the harness did not rerun
  exp4's lemmas over code they own. One real fault (wrong trap code) was
  rejected only by an unsupported-instruction error, never disproved. Six
  accepted mutants are judged harmless by hand reading only.
- Across the solver teeth runs most mutants (41–42 of 60, 42 of 80) were
  rejected by tool failure, which is not evidence about the mutant.
- Fail-closed status (9, cell offset, 0 steps) is my invention, not in the
  spec, and it once masked a validator fault from the tests.

## Worst remaining risk

**The proofs are per-block lemmas glued by hand, checked by an unverified
lifter.** No tool checks that one block's exit state is the next block's entry
state, the induction over cells is not mechanised, exp4's step lemmas hold at
one fixed cell index, and both lifters are mine, share a design and were never
compared with an independent x86 implementation. A reader could take "all
proved" for an end-to-end result. It is not one.

## For integration with Lean and Rust, checked against AnTT, small scope

Integrate (ideas and checks, not c6 code):

1. The static byte scan of the engine: allowed instruction set, protected
   registers, count of computed jumps and returns. No solver, no spec
   transcription.
2. The forbidden-bit validator table, with a generated-versus-spec table
   check. Valid only while every field limit is a power of two; state that as
   a constraint.
3. The nine killing cases in `exp2/triage.py` and the rule behind them:
   invalid cells at several positions of longer programs; header edge N = 0.
4. Tool rules: solver `unknown` and every tool error are failures; counts are
   printed from data; reruns never overwrite results; accepted mutants are
   each read; model addresses above 4 GiB.
5. If byte-level proof is wanted: state the lemmas in Lean so composition is
   checked there, and treat any x86 lifter as untrusted until differentially
   tested. That is where an AnTT comparison is meaningful: same statement,
   two checkers.

Avoid:

- adopting c6 or any k-build as engine code
- the sentinel fuel trick
- citing exp3 at all, or citing exp4/exp5 as an end-to-end proof
- treating the masked executor as a substitute for validation
- carrying the invented fail-closed status into a spec without a decision
- reading instruction counts as performance

Not examined here and left to others: profile 1, loops, output staging, Rust
or Lean code, AnTT itself, async or I/O.

## One objection to the forwarded external review (ExternalEm2)

It states a root cause for the early-reject timing swing (32-byte alignment of
the zeroing sweeps). What it shows is a correlation between address mod 32 and
the ratios. That is a good hypothesis, not an identified mechanism, until one
discriminating run separates it from the alternatives (for example the same
sweep with the second zeroing removed, or with a non-`rep` fill). Its "no
soundness bugs found" is likewise a reviewer's statement, not evidence. I did
not run anything from it.

The machine study is closed here.
