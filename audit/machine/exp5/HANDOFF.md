# Experiment 5 handoff (Emperor B0, experimental kernel c6)

exp1–exp4 are unchanged. Subject is `exp2/bin/c6.bin`, read as bytes and never
executed. **c6 is an experiment. It is not the Emperor engine or its validator,
and nothing here is a result about them.** Internal review only. Self-assessed;
not yet replayed. A model argument about bytes, not a statement about any
deployed runtime, hardware or PCP-OS.

Corrections to earlier prose are in `CORRECTIONS.md` (the opcode count is 20,
not 24; exp3 proved 16 of 20, not 20 of 24).

## What was added

exp4 covered executor setup and one dispatch step. exp5 adds the blocks around
them as small separate properties (`emperor_symcheck3.py`), so that every
instruction on the path from entry to return is inside some lemma.

All counts below are printed by the tool from `results/symcheck3_run1.json`.

| Lemma | From → to | Instances proved | Paths | Obligations |
|---|---|---:|---:|---:|
| H | entry, zeroing, header checks → reject, or first cell check | 1 of 1 | 12 | 12 |
| V | one validator cell, slow path → reject, next cell, or loop exit | 256 of 256 | 314 | 314 |
| Q | one validator cell, fast path → slow path, or next cell | 256 of 256 | 294 | 294 |
| T | input-length and budget checks → reject, or executor setup | 1 of 1 | 3 | 3 |
| E | each of 5 exits → `ret` | 5 of 5 | 6 | 32 |

V and Q have one instance per opcode byte value (0–255), not per defined
opcode. No obligation was refuted and no tool failure occurred on the
unmodified binary. Run time 40 seconds.

What each says, in the spec's terms:

- **H**: result bytes 0–287 and private bytes 10240–16383 are zeroed and no
  other mailbox byte is written; the four home slots receive rbx, rsi, rdi,
  rbp; a header fault yields exactly the first applicable (code, offset) of
  the ordered table in spec/0.md; otherwise the cell loop starts with the
  right pointers.
- **V**: for any cell bytes at any index, the slow path rejects with exactly
  (9 | 10 | 11, offset of the cell or of the first offending field) when the
  spec says so, and otherwise advances; return placement included.
- **Q**: the fast path advances past a cell only if the spec accepts that cell
  as a nonfinal cell; anything else is handed to the slow path unchanged.
- **T**: (12, 10) on an input-length mismatch, else (13, NONE) on budget above
  1048576, else executor setup.
- **E**: from a reject, a trap at cell i, a return, the fuel limit at cell i,
  or the fail-closed path, the 288 result bytes are exactly the spec's
  encoding (status, offset, steps, zero count, value, zero buffer), scratch is
  zero, the four saved registers are restored, and no byte outside the result
  is written. A trap at cell i reports offset 16 + 8i and i + 1 steps; the
  fuel limit reports 32, offset 16 + 8i and i steps.

Two supporting checks:

- `emperor_spec_crosscheck.py`: the header and cell rules as transcribed for
  the proofs agree with `model.py` on 4,000 header and 20,480 cell cases
  (seed 1), 0 mismatches. This tests the claims, not the kernel.
- `emperor_static_scan.py`: 284 instructions, all within the modelled set;
  none writes rsp or r12–r15; one indirect jump; one `ret`.

## Teeth, and what it exposed

80 single-bit flips in all code outside the handler range exp4 had mutated
(`results/mutate3_80_1.json`): 17 refuted, 42 rejected by tool failure only,
**21 accepted by the exp5 lemmas**. That is a poor score, and the reason is a
flaw in my harness: it reran only the exp5 lemmas, although its range includes
executor setup and the trap stubs, which belong to exp4's lemmas.

Triage of the 21 (`emperor_triage_accepted.py`, `results/triage_accepted.json`,
which reruns exp4's properties on each; classes below combine that with my
reading of each instruction):

| Count | Class |
|---:|---|
| 7 | in executor setup; refuted by exp4's setup lemma |
| 7 | in executor setup; exp4 tool failure (undecodable, unsupported, or a read at an unnamed address). Rejected, not disproved |
| 1 | `jmp` in a trap stub became `jrcxz`: a real fault (shift count ≥ 64 would report 36, not 35). Rejected only because the exp4 lifter does not know `jrcxz`. Not disproved |
| 4 | unused encoding bits; same instruction (argued by hand) |
| 1 | conditional jump retargeted to another jump that falls through to the same place (argued by hand) |
| 1 | 64-bit `sub` on the cell pointer became 32-bit on the fail-closed path. Harmless there because the upper half is dead, **but it exposed a real blind spot**, next paragraph |

The stored file's own tally is 7 refuted, 11 tool failure only, 3 accepted by
all. It differs from the table because three harmless mutants drew an exp4
tool failure unrelated to them (finding 2 below); the table files them by
what the instruction change actually is.

Three findings from this, none flattering:

1. **Mailbox below 4 GiB hid pointer truncation.** exp4 and exp5 both placed
   the modelled mailbox at 0x2000000, so a pointer operation cut to 32 bits
   proves just as well. `emperor_highbase.py` reruns every exp4 and exp5
   property with the mailbox at 0x7f1234560000: all instances still prove
   (`results/highbase.json`). The code address is still low, so truncation of
   code pointers remains unexercised.
2. **exp4 has a nondeterministic solver timeout** on the multiply opcode's
   branch-feasibility query. Rerunning exp4's properties on three harmless
   mutants gave "solver unknown" on multiply for one of them in one run and
   none in another. It fails closed, so it cannot produce a false pass, but
   exp4's pass is not guaranteed reproducible on a loaded machine. The exp4
   split removed arrays from the obligations but not from that one query.
3. **A mutation score is only as good as its scope.** A gate must run every
   lemma on every mutant. Mine did not, and 15 of the 21 "accepted" were
   simply outside what was being checked.

"Rejected by tool failure" (42 of 80 here) is not evidence about the mutant.
Constructed faults say nothing about how often such faults occur.

## Self-critical accounting: what is still not established

1. **Composition is by inspection.** Each lemma's exit state was written to
   match the next lemma's entry state, and I checked the seams by hand, but
   no tool checks that they match, and the induction over cells is not
   mechanised. This is the largest remaining gap.
2. **exp4's step lemmas are at one fixed cell index** (cell 5), not a
   symbolic one. exp5's exit lemmas use a symbolic index. I believe the step
   code is position independent, but that is not proved. exp4 is frozen, so
   this stays open rather than being patched in place.
3. **The step lemma's return value** is r[x] at the return cell; that the
   spec's function of the whole program equals the composition of steps is
   the semantics itself and is outside any of this.
4. **Trusted and unverified**: two small lifters of mine (exp4 and exp5 share
   a design and therefore share blind spots), the disassembler, the solver.
   The teeth runs exercise them and do not verify them.
5. **Shared readings**: proofs, oracle cross-check and the earlier emulated
   tests all rest on one author's reading of spec/0.md and spec/abi.md.
6. **ABI assumptions used**: stack and mailbox disjoint and nonwrapping,
   direction flag clear on entry, mailbox at the address in rcx. The stated
   256-byte input storage and 8208-byte image storage are used as bounds.
7. **Fail-closed status** (9, cell offset, 0 steps) on the two impossible
   paths is c6's invention; lemma E proves c6 does what I chose, not that the
   choice is right.
8. **Not addressed at all**: timing, speculation, hardware, PCP-OS, and any
   engine other than c6.

## Highest-leverage idea for a deployment-quality improvement

Do not adopt c6. Port the *method* to the Emperor engine as a build gate, in
this order, stopping wherever it stops paying:

1. **Static scan** of the engine bytes (allowed instruction set, protected
   registers, count of indirect jumps and returns). Half a page, no solver,
   no spec transcription, and it would have caught a whole class of ABI faults.
2. **Confinement by block**: every memory access inside the mailbox and every
   computed jump on a handler entry, with unnamed reads over-approximated. It
   needs no functional spec, so there is nothing to mistranscribe.
3. **Functional block lemmas** with named-location memory, fail-closed tool
   rules, counts printed from data, and a mutation run whose accepted mutants
   are each read.

The one thing I would build before any of that, because it attacks the
weakest link: **validate the lifter itself against an independent x86
implementation**, instruction by instruction on random concrete states. It is
a small differential test and it turns "my lifter is trusted" into a sample
with a number on it.

Alternative view worth holding: for an engine that already has a Lean model
and extensive emulated sweeps, steps 1–2 may be all that is worth taking. Step
3 cost five experiments to get right on a kernel a third the size.

## Reproduce

    python exp5/emperor_symcheck3.py            # writes a new results/symcheck3_runN.json
    python exp5/emperor_spec_crosscheck.py 1
    python exp5/emperor_static_scan.py
    python exp5/emperor_symcheck3.py mutate 80 1   # slow
    python exp5/emperor_triage_accepted.py         # slow
    python exp5/emperor_highbase.py

`results/symcheck3.json` is the first run, made before a behaviour-preserving
refactor (header rules moved into a function); `symcheck3_run1.json` is the
run after it. Their summaries are identical.
