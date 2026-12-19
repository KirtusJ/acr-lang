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

-- Offsets here are within the mailbox. The ABI separately assumes that
-- the entire mailbox is mapped and does not wrap in the host address space.
theorem region64 (i : BitVec 64) (base len limit width : Nat)
    (layout : base + limit ≤ 16384) (hlen : len ≤ limit) (hw : 0 < width) :
    (width ≤ len ∧ i ≤ BitVec.ofNat 64 (len - width)) ↔
    (∀ j : Nat, j < width →
      base ≤ base + i.toNat + j ∧
      base + i.toNat + j < base + len ∧
      base + i.toNat + j < base + limit ∧
      base + i.toNat + j < 16384) := by
  rw [BitVec.le_def, BitVec.toNat_ofNat, Nat.mod_eq_of_lt (by omega : len - width < 2 ^ 64)]
  constructor
  · intro h j hj
    omega
  · intro h
    have last := h (width - 1) (by omega)
    omega

theorem scratch64 (i : BitVec 64) (w : Nat) (hw : w = 1 ∨ w = 8) :
    (w ≤ 2048 ∧ i ≤ BitVec.ofNat 64 (2048 - w)) ↔
    (∀ j : Nat, j < w → 13312 ≤ 13312 + i.toNat + j ∧
      13312 + i.toNat + j < 15360) := by
  rw [region64 i 13312 2048 2048 w (by decide) (by decide) (by omega)]
  constructor
  · intro h j hj
    exact ⟨(h j hj).1, (h j hj).2.1⟩
  · intro h j hj
    have := h j hj
    omega

theorem staged64 (i : BitVec 64) (len w : Nat) (hi : len ≤ 256) (hw : w = 1 ∨ w = 8) :
    (w ≤ len ∧ i ≤ BitVec.ofNat 64 (len - w)) ↔
    (∀ j : Nat, j < w → 15360 ≤ 15360 + i.toNat + j ∧
      15360 + i.toNat + j < 15360 + len ∧ 15360 + i.toNat + j < 15616 ∧
      15360 + i.toNat + j < 16384) :=
  region64 i 15360 len 256 w (by decide) hi (by omega)

#print axioms region64
#print axioms scratch64
#print axioms staged64
#print axioms accessOK_iff_bytes
#print axioms access64
#print axioms cellBounds
end ACR.B0
