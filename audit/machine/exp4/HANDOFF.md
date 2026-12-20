# Experiment 4 handoff: stricter SMT check of c6, unknowns closed

Author: Fable. exp1–exp3 untouched. `exp2/bin/c6.bin` is read, never executed.
Assessor relation SELF; not replayed. A model argument about bytes, not a
statement about any deployed runtime.

## Codex's concern about exp3: correct

`exp3/symcheck.py` `feasible()` returned `check() == sat`, so a solver
`unknown` dropped that branch silently. That is an unsound acceptance path.
exp3's "proved" rows therefore stand only as far as no branch query timed out,
and exp3 did not record whether one did. Treat exp3's results as superseded by
this run, not as independent support.

One correction to the relayed reading: exp3 did not pass an opcode with zero
exit paths (it required a non-empty result list), but it did so by accident of
structure rather than by rule. exp4 makes it a rule.

## Fail-closed rules now in the tool

- solver `unknown` anywhere raises a tool failure
- unsupported instruction, undecodable bytes, unmodelled flag, a read that
  matches no named location, a read that may overlap an earlier write, a
  non-constant jump target, an over-long path: tool failure
- both sides of a branch infeasible: tool failure
- assumptions must be satisfiable before anything is checked
- an opcode passes only with at least one finished path, every path at a
  named exit, every obligation `proved`; any crash is a failure

## The split that closed the four unknowns

No SMT arrays. Each memory read must be *proved* to hit one of a few named
locations (r[x], r[y], r[z], p[x], p[z], input at r[y], the two limit slots,
the cell, constant code) and then yields that location's variable. Writes are
logged. The claim becomes pure bit-vector arithmetic: the write log is exactly
the spec's write (address, width, value) or empty. Aliasing is covered by
asserting only what every memory satisfies (equal address and width, equal
contents). A second sound step: an obligation is first tried without the path
condition, since a claim proved from fewer assumptions holds under more.

## Result (`results/symcheck2.json`, 52 seconds)

| Property | Scope | Outcome |
|---|---|---|
| A function | 24 defined opcodes, validated fields, any limit pointer above the cell | proved, 24 of 24 (sub, mul, div, mod included) |
| F out of fuel | cell pointer at or past the limit | proved: goes to the limit exit, touches no memory |
| S setup | executor setup block, arbitrary header N, L and budget, no validator | proved: establishes the start state A and B assume; at most 1024 cells, never more than N or budget, L clamped to 256 |
| B confinement | 256 opcode bytes, arbitrary fields | proved, 256 of 256 |
| C no divide fault | every `div` | proved |

No obligation was refuted on the unmodified binary. I did not observe a
disproof of c6.

## Teeth (60 single-bit flips in dispatch and handlers, seed 1)

First run, before property F existed: 13 refuted, 41 tool failure only,
6 accepted. I inspected all six (`show_accepted.py`):

- 3 flips in alignment padding after an unconditional jump: unreachable
- 1 unused prefix bit: identical disassembly
- 1 `jmp next` retargeted two bytes early, executing an extra `add al, imm`
  on a dead register: equivalent for this property
- 1 **real scope gap**: the out-of-fuel branch target was corrupted and A did
  not notice, because A assumed fuel remained. That is why F was added.

Rerun with F, same 60 flips (`results/mutate_60_1.json`, which replaces the
first run's file): 13 refuted, 42 tool failure only, 5 accepted. The corrupted
out-of-fuel branch is no longer accepted; it moved to "tool failure only"
(control leaves the code), so it is rejected but not formally refuted. The
five still accepted are the five argued harmless above. That argument is by
hand, for this property only. "Tool failure only" (41 of 60) means the mutant was not
accepted but also not disproved. It is a rejection, not evidence about the
mutant. A constructed fault says nothing about field prevalence.

## Still not covered

- the validator, entry, zeroing, the exits after `trapc`/`xspent`/`tlimit`/
  `fault0` (status, offset, spent, value written to the result), and return.
  So: no end-to-end statement, and status/offset/steps are test-only.
- composition: A, F, S and B are per-step lemmas whose pre- and post-states
  line up by inspection (S's post-state is A's pre-state; the step write bound
  excludes the limit slots). I did not mechanise the induction over cells.
- the lifter (about 150 lines, my own), capstone decoding and z3 are trusted.
  The teeth run exercises them; it does not verify them. One independent
  check: all results agree with 18,256 emulated differential cases from exp2,
  which use a different x86 implementation (Unicorn). Overlap: same author,
  same reading of spec/0.md, same spec text for both.
- `div` is modelled as 64-bit only under the proved obligation rdx = 0.
- hardware, timing, PCP-OS: nothing.

## Forwarded items read (untrusted; no code from them was run)

- **Outside1.md.** It reviews files not in this workspace (`engine/run.s`,
  the Lean proofs, PCP-OS sweeps), so I cannot confirm or reject its audit
  claims. Arithmetic I could check locally, all correct: F95 =
  31940434634990099905 and F96 = 51680708854858323072; F93 < 2^64 < F94;
  Euclid on (F92, F93) takes 92 reductions; 1048577 x 1048576 + 1048577 is
  about 1.1e12, below 2^41. Its "no soundness bugs found" is a reviewer's
  statement, not evidence I can weigh. Its suggestion of binary-level SMT
  checking is the direction exp3/exp4 took; its claim that BREAK is free for
  the static bound I did not test and would not accept without the profile 1
  cost rule in front of me.
- **CoreReadback.md.** Read. Applied here: this handoff discloses overlapping
  inputs and absent review, keeps exp3's defect on record instead of
  overwriting it, and treats the relayed FYIs as material, not as a change of
  commission.
- **Tidebird.md.** Same text as relayed before; my one observation (the move
  rule is symmetric, so searching from the goals is valid if waits follow the
  same rule) is unchanged and still unchecked against the program.

## For the proposed byte validation of the main engine

What transferred cleanly within c6, and what I would expect to matter there:

1. Named-location memory instead of arrays. This was the difference between
   four timeouts and a 52-second run.
2. Fail-closed tool rules first, proofs second. exp3 had the proofs and not
   the rules.
3. A mutation run whose accepted mutants are each inspected. It found a real
   scope gap that the proofs alone hid.
4. The main engine has loops and output writes. Per-step lemmas still apply,
   but I have not seen that code and make no claim it will go through.

## Reproduce

    python exp4/symcheck2.py              # A, F, S, B; writes results/symcheck2.json
    python exp4/symcheck2.py mutate 60 1  # teeth; several minutes
    python exp4/show_accepted.py          # disassemble accepted mutants
