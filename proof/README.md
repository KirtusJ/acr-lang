# Lean checks

All proofs use Lean 4.19.0. No proof assistant runs in the Emperor engine. The [integration record](../review/B5.md) distinguishes a theorem, a file check and execution evidence.

## Fixed maker and checker

Run `python -O tests/lean6.py` with the same toolchain. [Construct](Construct.lean) decodes the two fixed cell lists from literal 64-bit words. It models successful straight-line input accesses at fixed offsets, register operations, checked arithmetic and aligned output writes. [ConstructClaim](ConstructClaim.lean) states the acceptance condition using an explicit template and compares the fixed files against the word encoding. [The driver](../tests/lean6.py) reuses the B5 replay with a different list of names.

The theorem treats full input words and sufficient fuel as part of its domain. It drops the two header words before evaluating an image. It proves a statement about an already admitted subset. General validation, parsing arbitrary input bytes into words, precise traps, output publication, snapshot copying, x86 code and the host OS remain outside that proof. See the [B6 review](../review/B6.md) for the tests of those boundaries.

## Recheck one binary

From a trusted checkout with Lean on the path, run `python -O tests/lean.py`. It compiles in a fresh directory and reports the observed dependencies in `out/reserve-proof.json`. Inspect the [model](Reserve.lean), [independent statement](Claim.lean) and [kernel replay](Replay.lean) together. The five deliberate changes in [the driver](../tests/lean.py) check sensitivity to a different program, an incorrect return charge, a weakened theorem, an extra local axiom and an altered dependency report.

The object checked by Lean is a literal 72-byte list. The supported decoder checks the complete header and only the instruction forms used by this example. A missing decoding denotes a case outside the theorem. The deployed file is compared in a separate I/O action. No trusted hash axiom enters the proof.

| Statement | Scope |
|---|---|
| `decoded` | The literal decodes to seven particular instructions with an eight-byte input. |
| `rawContract` | The model returns the predicted result for every byte list and natural budget, including values outside the transport domain. |
| `wire`, `reserveAudit` | All bytes of the modeled response, including rejection and exhaustion, match the stated fields. |
| `le_lt`, `read_put`, `resultLength`, `exactValue` | Word range, field serialization on fitting values, response length and the success case. |
| `lowest` | A bit remains set precisely when it was set and at least one lower bit was set. The characterization includes zero. |

The independent statement uses the model's encoders and evaluator. An error in their meaning could survive both checks. Lean replays safe total declarations using the **same kernel** and standard imports. The loader, elaborator, import path, toolchain, filesystem, reviewer interpretation and link between abstract execution and native execution still matter. Never feed an untrusted Lean object to this procedure. See [Validating a Lean proof](https://lean-lang.org/doc/reference/latest/ValidatingProofs/) and [the replay implementation](https://github.com/leanprover/lean4/blob/v4.19.0/src/Lean/Replay.lean).

## Other proof scopes

- [Bounds](Bounds.lean) checks address inequalities. [Control](Control.lean) bounds charges in an abstract control tree.
- [Euclid](Euclid.lean) proves the 92-reduction result in the mathematical loop model.
- [Predicates](Predicates.lean) checks bit-vector relations for the validator. [Direct](Direct.lean) treats reserve and credit with reduced input semantics. Some earlier proofs rely on native Boolean reduction. Run `lean -s 32000 proof/Direct.lean` from the root to see the exact report.
