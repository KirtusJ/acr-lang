# Lean checks

For the mathematical contracts of Emperor Mathematics see [digit arithmetic and exact sums](../mathematics/README.md#verification) and [rounding, overflow and ties](../mathematics/round32.md#verification-and-limits). Each operation has a separate Lean replay.

For [saturating multiplication](Saturate.lean), run `python -O tests/saturate.py`. Its 14-instruction model has a separate [arithmetic argument and byte check](../library/README.md#register-arithmetic).

All proofs use Lean 4.19.0. No proof assistant runs in the Emperor engine. A theorem about a mathematical object, a comparison with the file on disk and a recorded execution check different properties.

## Dispatch in two x86-64 engines

[Dispatch.lean](Dispatch.lean) models the control transfers in two windows of the linked code. For any zero-extended byte in r11d at offset 651, the proof checks that both engines leave the windows at the handler offset specified for that opcode. There are 30 admitted opcodes. All six memory operations share one entry. The other 226 bytes map to the internal failure handler. Ordinarily validation rejects such a byte before execution.

The model uses a small decoder for the actual CMP, TEST, Jcc and JMP encodings present here. The conditional branches use unsigned equality and order. Each step covers one unconditional jump or a comparison followed immediately by a conditional branch. A bound of 29 includes the check for leaving the windows. This bound says nothing about the cost of executing the handler. See Intel’s [instruction set reference, volume 2](https://www.intel.com/content/www/us/en/developer/articles/technical/intel-sdm.html).

Build with `cmd\tree.cmd` on Windows x64. Run `python -O tests/tree.py` with Lean 4.19.0, Clang, LLD, Unicorn and pyelftools installed. The [test](../tests/tree.py) reassembles with extra symbol aliases, checks the text against both installed flat binaries, and compares the literal words and destination tables with the Lean source. It checks the load sequence before dispatch and separately emulates all byte values with two initial flag patterns. It challenges the Lean checks with a changed jump displacement, a wrong opcode assignment and insufficient execution steps.

The proof assumes entry at the stated PC with the opcode in the stated register. It relies on the decoder model, the interpretation of the symbol table, the association of names with intended operations and the external byte comparison. It does not verify the instruction fetch, validator, handler bodies, register invariants across calls, speculative execution or the operating system. Agreement on the destination is only one part of implementation correctness.

## Fixed maker and checker

Run `python -O tests/lean6.py` with the same toolchain. [Construct](Construct.lean) decodes the two fixed cell lists from literal 64-bit words. It models successful straight-line input accesses at fixed offsets, register operations, checked arithmetic and aligned output writes. [ConstructClaim](ConstructClaim.lean) states the acceptance condition using an explicit template and compares the fixed files against the word encoding. [The driver](../tests/lean6.py) checks the declarations and axiom dependencies.

The theorem treats full input words and sufficient fuel as part of its domain. It drops the two header words before evaluating an image. It proves a statement about an already admitted subset. General validation, parsing arbitrary input bytes into words, precise traps, output publication, snapshot copying, x86 code and the host OS remain outside that proof. See the [execution tests](../tests/construct.py).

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

## Fixed-width input

[Fold](Fold.lean) treats a single owner processing a sequence of batches. It proves arithmetic facts about batch size and number of calls, balance of unused and spent credit, count conservation on completion and veto of a rejected transition. The model starts after the two interface probes and takes acceptance as an input. The [proof driver](../tests/fold_proof.py) also requires three erroneous changes to fail. See the [driver contract](../cmd/empfold.md) for obligations left to the implementation.

## Other proof scopes

- [Bounds](Bounds.lean) checks address inequalities. [Control](Control.lean) bounds charges in an abstract control tree.
- [Euclid](Euclid.lean) proves the 92-reduction result in the mathematical loop model.
- [Predicates](Predicates.lean) checks bit-vector relations for the validator. [Direct](Direct.lean) treats reserve and credit with reduced input semantics. Both files use `bv_decide`. Inspect their dependencies by running `lean -s 32000 proof/Direct.lean` and `lean -s 32000 proof/Predicates.lean` from the root. Any `Lean.ofReduceBool` dependency requires trust in native Boolean reduction.

## Integer square root

[IntegerRoot.lean](IntegerRoot.lean) checks the [128-byte target](../library/packer/targets/isqrt64.emp) against a decoder for one fixed control layout. The `image` theorem gives the unsigned floor square root and a charge of 231 for the modeled execution. Its input is a natural number below $2^{64}$. The theorem assumes the numerical word has already been read correctly. General validation, short budgets and x86-64 execution are outside this proof.

Run `python -O tests/integer_root.py` from the root with Lean 4.19.0. The test checks nine dependency reports, compares the bytes on disk and requires five rejected changes. See [coverage](../library/packer/verification.md) and the [proof record](../evidence/b9/integer-root.json).
