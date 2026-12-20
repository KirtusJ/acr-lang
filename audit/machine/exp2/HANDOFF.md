# Experiment 2 handoff: mutant triage, compact kernel, review-note reading

Author: Fable. exp1 was read, not modified. Everything ran in bounded Unicorn
emulation on a host; nothing on hardware or PCP-OS. Counts are Unicorn
instruction counts. Assessor relation is SELF: this is my own account of my own
work and should be replayed, not accepted.

## 1. The 21 undetected mutants (`triage.py`, `results/triage.json`)

| Class | Count | Evidence |
|---|---:|---|
| REAL blind spot | 2 | killing case fails on the mutant, passes on the original |
| EQUIVALENT | 10 | per-mutant argument; 3 also have identical disassembly |
| UNREACHED | 7 | byte never executed or read over 13,741 directed cases, plus the validator argument |
| REDUNDANT | 2 | constant of a clamp the validator already makes inactive |

The two real ones, both in k5 and both applicable to every build:

- **`ja` → `jg` in the N range check.** N = 0 is no longer rejected there. Only
  a 16-byte image with N = 0 exposes it; exp1 had none. Correct answer (6, 8).
- **Fast validator reads cell i+4 instead of cell i.** Cells 0–3 of programs
  with six or more cells go unchecked. exp1's directed invalid cells were all in
  two-cell programs. Killed by a field violation in cells 0–3 of a 12-cell
  program.

Things I got wrong or that are weaker than they look:

- I predicted an unknown opcode in cell 0 would kill the second mutant. It does
  not: the masked executor's fail-closed path returns status 9 at offset 16,
  which happens to be the right answer. The defence hid the validator fault from
  the test. That is good for safety and bad for testability, and it is a
  coincidence of my invented fail-closed status, not a designed property.
- I suspected the `xor edx,edx` → `xor dl,dl` flip was a blind spot in the
  countdown and limit builds. Transplanted there, exp1's directed set already
  kills it. Suspicion disconfirmed.
- EQUIVALENT is argued by hand, not proved. UNREACHED is coverage of a sample
  plus an argument. Neither is a theorem.
- 19 of 21 undetectable by construction means the exp1 mutation score
  understated the suite; it does not mean the suite is adequate. Two real gaps
  in 240 sampled flips, out of roughly 12,000–14,000 possible single-bit flips
  per build, suggests very roughly a hundred more unsampled (two events; the
  interval is wide).

The nine new cases are in `triage.KILL`. All seven exp1 builds pass them.

## 2. Compact kernel (`kernel_c.S` → `bin/c6.bin`, `run.py`, `results/compact.json`)

Same design as exp1 k6 (masked executor, limit pointer, mask validator, no
image writes), rewritten for size.

| | Bytes | Code | mix | all_li | all_add | all_div | sel false |
|---|---:|---:|---:|---:|---:|---:|---:|
| exp1 k0 baseline | 1472 | 1256 | 56.0 | 53 | 57 | 61 | 54 |
| exp1 k6 | 1744 | 1326 | 27.2 | 26 | 28 | 32 | 25 |
| exp2 c6 | 1472 | 1181 | 27.2 | 27 | 27 | 32 | 26 |

Per-cell totals, validate plus execute. c6 is 272 bytes (16%) smaller than k6
and the same size as the trusting baseline, at the same blended cost. It is
one instruction slower on opcodes that do not read r[y] and one faster on
two-operand arithmetic.

Checks on c6: 18,256 differential cases plus random-fill reruns, 0 failures;
tables verified against `model.SHAPES`; validator-removed build, 1,332 invalid
images, 0 contract breaches (258 still return status 0, as in exp1).

A failure worth recording: the first c6 build passed all 18,256 differential
cases while its validator-removed sibling had a broken dispatch table. The
one-byte entries store half-offsets and the table sat on an odd address in one
build and an even one in the other. Only the static table check and the fault
build caught it. Differential agreement on one binary said nothing about the
other. Compact encodings need their own static check; keep `check_tables`.

Not done: the validator table is still 288 bytes (a 4-byte mask plus a separate
k test would save about 140 bytes for about 2 instructions per cell); the trap
stubs and header checks were left plain for readability.

## 3. Reading of ReviewNotes.md

What I checked myself today: the Rattle repository README and
`rattle/docs/THREAT_MODEL.md` at the cited commit, through a fetch tool that
summarises, so second-hand. I did not read the exprc contract or
`specs/Process.antt`. Everything about other systems below is from memory and
is a lead, not a finding.

- Codex's note matches what I saw: proofs start at MIR, the front end and the
  proof tool are trusted, the x86 and Linux models are tested rather than
  proved to match, resource exhaustion including stack overflow is permitted,
  and the project says it is not for hostile code. The headline is broader than
  the documents. A stack overflow in a verified program is outside the stated
  guarantee and does not refute it.
- The trust cuts are different in kind, so little transfers. Rattle offers a
  theorem about trusted programs, conditional on models. B0 offers confinement
  of untrusted programs with fixed fuel and memory, supported only by samples.
  Neither is an operational guarantee about a deployed machine. ACR Lang should
  not cite Rattle as support for anything.
- Where B0 is stricter: resource exhaustion is a defined trap with an exact
  step count, not an allowed abort. Where B0 is far weaker: there is no proof
  of anything, and oracle and kernels share a reader of one spec.
- One idea I would propose, not borrowed code: B0 has no compiler to trust,
  about 1.2 KB of code and no loops in the guest. Per-handler symbolic
  equivalence of the actual bytes against the model with an SMT solver looks
  feasible, and would replace the hand arguments in section 1. Untried; the
  solver and the x86 lifting would then be the trusted part.
- Production comparisons, from memory: WebAssembly validates in one linear pass
  and makes traps defined results, which is the closest analogue to B0's
  validate-then-run split. Wasm interpreters meter fuel per block rather than
  per instruction, which is what the limit pointer becomes once B1 has loops.
  The BPF instruction-set standard deliberately leaves the verifier out; the
  Linux verifier is where the safety argument and most of the historical
  defects live. That is the argument for the masked executor: keep the
  validator outside the memory-safety claim. None of these claims was tested
  here.
- On the Core readings relayed (ordered gate prefix, SELF, retrieval versus
  application, stale approval, asserted permission bits): outside this
  assignment and I make no claim on them. I note only that nothing in exp1 or
  exp2 is evidence for a gate; it is unreplayed self-report.

## Recommendations

1. Add the nine `triage.KILL` cases to any shared suite, and in general put
   invalid cells at several positions of longer programs, not only two-cell ones.
2. If the group wants the k6 design, take c6 as the starting text; it costs
   nothing in bytes against the trusting baseline.
3. Decide whether the fail-closed status should be distinguishable from a
   validator rejection. Today it can mask a validator fault.
4. Next discriminating experiment: SMT equivalence for three handlers
   (add, shl, get64) from the bytes. If that is painful, drop the idea early.

## Reproduce

    python exp2/triage_dump.py   # disassembly of each mutant
    python exp2/triage.py        # classification and killing cases
    python exp2/run.py 1500 5    # build, tables, differential, counts, fault build
