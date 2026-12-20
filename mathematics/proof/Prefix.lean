import Std

namespace EmperorMathematics.Binary32

def digit (x i : Nat) : Nat :=
  (x / 2 ^ (32 * i)) % 2 ^ 32

def lowPrefix (x : Nat) : Nat → Nat
  | 0 => 0
  | i + 1 => lowPrefix x i ||| digit x i

theorem lowPrefix_eq_zero_iff (x i : Nat) :
    lowPrefix x i = 0 ↔ x % 2 ^ (32 * i) = 0 := by
  have or_zero (a b : Nat) : a ||| b = 0 ↔ a = 0 ∧ b = 0 := by
    constructor
    · intro h
      have ht (j : Nat) :
          a.testBit j = false ∧ b.testBit j = false := by
        have e := congrArg (fun n : Nat => n.testBit j) h
        simpa [Nat.testBit_or] using e
      constructor
      · apply Nat.eq_of_testBit_eq
        intro j
        simpa using (ht j).1
      · apply Nat.eq_of_testBit_eq
        intro j
        simpa using (ht j).2
    · rintro ⟨rfl, rfl⟩
      rfl
  induction i with
  | zero => simp [lowPrefix, Nat.mod_one]
  | succ i ih =>
    rw [lowPrefix, or_zero, propext ih, digit, Nat.mul_succ, Nat.pow_add]
    simp only [← Nat.dvd_iff_mod_eq_zero]
    have hp : 0 < 2 ^ (32 * i) := Nat.pow_pos (by decide)
    constructor
    · rintro ⟨⟨k, rfl⟩, h⟩
      rw [Nat.mul_div_cancel_left k hp] at h
      obtain ⟨t, ht⟩ := h
      exact ⟨t, by rw [ht, Nat.mul_assoc]⟩
    · rintro ⟨k, rfl⟩
      rw [Nat.mul_assoc, Nat.mul_div_cancel_left _ hp]
      exact ⟨⟨_, rfl⟩, ⟨_, rfl⟩⟩

theorem digit_pair (x i : Nat) :
    digit x i + 2 ^ 32 * digit x (i + 1) =
      (x / 2 ^ (32 * i)) % 2 ^ 64 := by
  rw [digit, digit, Nat.mul_succ, Nat.pow_add, ← Nat.div_div_eq_div_mul]
  generalize x / 2 ^ (32 * i) = y
  have h₀ := Nat.mod_add_div y (2 ^ 32)
  have h₁ := Nat.mod_add_div (y / 2 ^ 32) (2 ^ 32)
  have h₂ := Nat.mod_add_div y (2 ^ 64)
  rw [Nat.div_div_eq_div_mul, ← Nat.pow_add] at h₁
  omega

theorem lowPrefix_lt (x i : Nat) :
    lowPrefix x i < 2 ^ 32 := by
  induction i with
  | zero =>
    rw [lowPrefix]
    decide
  | succ i ih =>
    rw [lowPrefix]
    apply Nat.or_lt_two_pow
    · exact ih
    · exact Nat.mod_lt _ (by decide)

#print axioms lowPrefix_eq_zero_iff
#print axioms digit_pair
#print axioms lowPrefix_lt

end EmperorMathematics.Binary32
