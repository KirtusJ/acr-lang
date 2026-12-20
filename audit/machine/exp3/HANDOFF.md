# Experiment 3 handoff: SMT check of the executor bytes

Author: Fable. exp1 and exp2 untouched; `exp2/bin/c6.bin` is read as input and
never executed here. Assessor relation SELF. Not replayed by anyone.

## What was tried

`symcheck.py` lifts the instructions of one dispatch step of c6 (from `next`
back to `next`, or to a trap, return or fail-closed exit) into z3 and checks
the bytes, not the source, against statements written from spec/0.md.

## Result

| Property | Scope | Outcome |
|---|---|---|
| B confinement: every read inside the mailbox, every write inside result bytes 32–175, control ends at one of four exits | all 256 opcode bytes, arbitrary x, y, z, k | **proved, 256 of 256** |
| C no divide fault: divisor nonzero and rdx zero at every `div` | both div paths | **proved** |
| A function: each path gives the spec's trap code or the spec's new state, nothing else changed | 24 defined opcodes, validated field ranges | **proved for 20; unknown for 4** |

The four unknowns are sub (success path), mul (both paths), div and mod
(success path). z3 hit a 60-second limit; a second formulation also timed out.
Unknown is not proved and not refuted. Those four rest on exp1/exp2 testing only.

Teeth check, three deliberate single-bit corruptions: two were refuted
(`h_shr`, `h_eq`); the third produced undecodable bytes and the tool crashed
instead of giving a verdict. Three is a token sample, and a crash is a tool
defect, not a result.

## What this does and does not establish

- It is a statement conditional on a model: my 150-line lifter, capstone's
  decoding, and z3. None is verified. The lifter leaves shift flags unmodelled
  (use would raise) and supports only the instructions it met.
- It covers one step from an assumed start state: base registers as setup
  leaves them, pc below the limit, and the two input limits consistent with
  some L ≤ 256. **Setup, the validator, the exits, entry and return are not
  covered**, so this is not a proof of the kernel.
- The write bound (32–175) excludes the two limit slots, so the assumed state
  is preserved by every step. I checked that by the bound, not as a separate
  induction proof.
- It says nothing about hardware, timing, or PCP-OS.

## Which change is worth taking into the engine

My answer: **the masked executor together with a bytes-level confinement check
in the build**, not any of the speed changes.

Reasons: it is the only result here that is not a sample. It needed no
validator assumption, so later profiles and discipline modules can change the
validator without reopening the memory-safety argument. It ran over all 256
opcode bytes in about six minutes.

Attempts to falsify that answer:

- *Cost.* exp1 showed masking costs one instruction per cell and exp2 showed it
  costs no bytes. It is not free in speed. Stands, with that cost.
- *Does it carry to profile 1?* I have not seen the profile 1 contract. A
  per-step property composes over loops for free, which is in its favour. But
  branch targets and output writes are new access kinds; each needs its own
  mask or check before the same proof shape applies. Unverified, and the most
  likely place for this recommendation to fail.
- *Is the proof doing real work?* exp2's alignment bug would have been caught
  (jump to a non-handler address). The validator-loads-wrong-cell mutant would
  not: the validator is out of scope. So it does not replace the differential
  suite or the table check.
- *Function proof incomplete.* Four arithmetic opcodes unproved. If the group
  wants property A, mul and div need a different encoding or a second solver;
  I would not claim it today.
- *Trusted base moved, not removed.* Compared with a toolchain that proves
  compilation against an x86 model, this is far smaller in scope and its
  lifter is far less exercised. Wasm and BPF runtimes get confinement from a
  validator plus a host sandbox; here the executor confines itself and the
  validator supplies only meaning. That is a design choice, not a superiority
  claim.

Second, cheaper recommendation unchanged from exp1/exp2: the forbidden-bit
validator and the static table check, with exp2's nine extra cases.

## Note on the relayed PR (information only)

Not opened, not run. One observation on the argument as relayed: a move from
(a, p) to (b, 1−p) is allowed iff a passes at p and b passes at 1−p. The
reverse move needs exactly the same two facts, so the edge set is symmetric
and a search outward from the goals gives shortest distances, provided waits
obey the same rule and there are no one-way features. Whether the program
implements that rule is a separate question I did not examine.

## Reproduce

    python exp3/symcheck.py                  # full run, writes results/symcheck.json
    python exp3/symcheck.py 11 12 13 14      # the four unknowns only
    python exp3/symcheck.py flip=h_shr+7.6 19   # teeth check, expects REFUTED
