import Std

/- Mathematical obligations only. Not a theorem about assembly. -/
namespace ACR.B0

-- Proposed by the OpenAI API collaborator. Natural indexing is intentional.
def accessOK (i len width : Nat) : Prop :=
  width ≤ len ∧ i ≤ len - width

theorem accessOK_iff_bytes
    (i len width : Nat)
    (hlen : len ≤ 256)
    (hw : width = 1 ∨ width = 8) :
    accessOK i len width ↔
      (∀ j : Nat, j < width →
        512 ≤ 512 + i + j ∧
        512 + i + j < 512 + len ∧
        512 + i + j < 768) := by
  unfold accessOK
  constructor
  · intro h j hj
    omega
  · intro h
    have last := h (width - 1) (by omega)
    omega

-- The input index may itself be the largest word. Never add a width first.
theorem access64 (i : BitVec 64) (len width : Nat)
    (hlen : len ≤ 256) (hw : width = 1 ∨ width = 8) :
    (width ≤ len ∧ i ≤ BitVec.ofNat 64 (len - width)) ↔
    (∀ j : Nat, j < width →
      512 ≤ 512 + i.toNat + j ∧
      512 + i.toNat + j < 512 + len ∧
      512 + i.toNat + j < 768) := by
  rw [← accessOK_iff_bytes _ _ _ hlen hw]
  unfold accessOK
  rw [BitVec.le_def, BitVec.toNat_ofNat, Nat.mod_eq_of_lt (by omega : len - width < 2 ^ 64)]

theorem cellBounds (n i : Nat) (count : n ≤ 1024) (index : i < n) :
    1024 + 16 + 8 * i + 7 < 1024 + (16 + 8 * n) ∧
    1024 + (16 + 8 * n) ≤ 9232 := by omega

-- Substituting a machine-width addition in the guard would admit this index.
example : (0xffffffffffffffff : BitVec 64) + 8 ≤ 8 ∧
    ¬ accessOK 0xffffffffffffffff 8 8 := by
  unfold accessOK
  decide

#print axioms accessOK_iff_bytes
#print axioms access64
#print axioms cellBounds
end ACR.B0
