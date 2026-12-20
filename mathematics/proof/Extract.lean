import Std

namespace EmperorMathematics.Binary32

def baseBit (s : Nat) := 32 * (s / 32)
def lowCount (s : Nat) := s % 32
def window (x s : Nat) := x / 2^baseBit s % 2^64

private theorem split_mod_zero (x a b : Nat) (ha : 0 < a) :
    x % (a * b) = 0 ↔
    x % a = 0 ∧ x / a % b = 0 := by
  constructor
  · intro h
    obtain ⟨k, hk⟩ := Nat.dvd_of_mod_eq_zero h
    rw [hk, Nat.mul_assoc, Nat.mul_div_cancel_left _ ha]
    constructor
    · exact Nat.mod_eq_zero_of_dvd ⟨b * k, rfl⟩
    · exact Nat.mod_eq_zero_of_dvd ⟨k, rfl⟩
  · rintro ⟨hr, hq⟩
    obtain ⟨k, hk⟩ := Nat.dvd_of_mod_eq_zero hq
    apply Nat.mod_eq_zero_of_dvd
    refine ⟨k, ?_⟩
    have he := Nat.mod_add_div x a
    rw [hr, Nat.zero_add, hk, ← Nat.mul_assoc] at he
    exact he.symm

theorem extract (x s : Nat) (h : x < 2^(s+25)) :
    window x s / 2^lowCount s = x / 2^s ∧
    ((x % 2^baseBit s ≠ 0 ∨ window x s % 2^lowCount s ≠ 0) ↔ x % 2^s ≠ 0) := by
  have hs : baseBit s + lowCount s = s := by
    unfold baseBit lowCount
    rw [Nat.add_comm]
    exact Nat.mod_add_div s 32

  have hl : lowCount s < 32 := by
    unfold lowCount
    exact Nat.mod_lt s (by decide)

  have he : s + 25 ≤ baseBit s + 64 := by
    omega

  have ha : 0 < 2^baseBit s := by
    exact Nat.pow_pos (by decide)

  have hw : window x s = x / 2^baseBit s := by
    unfold window
    apply Nat.mod_eq_of_lt
    apply (Nat.div_lt_iff_lt_mul ha).2
    rw [Nat.mul_comm, ← Nat.pow_add]
    exact Nat.lt_of_lt_of_le h (Nat.pow_le_pow_right (by decide) he)

  have hp : 2^baseBit s * 2^lowCount s = (2 : Nat)^s := by
    rw [← Nat.pow_add, hs]

  rw [hw]
  constructor
  · rw [Nat.div_div_eq_div_mul, hp]
  · have hz := split_mod_zero x (2^baseBit s) (2^lowCount s) ha
    rw [hp] at hz
    constructor
    · rintro (hr | hq) hzero
      · exact hr (hz.mp hzero).1
      · exact hq (hz.mp hzero).2
    · intro hn
      by_cases hr : x % 2^baseBit s = 0
      · exact Or.inr (fun hq => hn (hz.mpr ⟨hr, hq⟩))
      · exact Or.inl hr

end EmperorMathematics.Binary32
