import Round
import Extract
import Prefix

namespace EmperorMathematics.Binary32

open EmperorMathematics.NearestEven

/-- t includes the guard bit. sticky records whether any still lower bit is set. -/
def incremented (t : Nat) (sticky : Bool) : Nat :=
  let q := t / 2
  if t % 2 = 1 ∧ (sticky = true ∨ q % 2 = 1) then q + 1 else q

theorem guard_round (x u : Nat) (hu : 0 < u) :
    incremented (x / u) (decide (x % u ≠ 0)) = roundIndex x (u * 2) := by
  unfold incremented roundIndex pick
  simp only [decide_eq_true_eq, ← Nat.div_div_eq_div_mul, Nat.mod_mul]
  have small := Nat.mod_lt x hu
  have g : x / u % 2 = 0 ∨ x / u % 2 = 1 := by omega
  rcases g with g | g <;> rw [g] <;> simp only [Nat.mul_zero, Nat.mul_one, true_and] <;>
    split <;> split <;> omega

theorem width_bound (x : Nat) :
    width x = (width x - 1) + 1 ∧ x < 2^(width x - 1 + 25) := by
  obtain ⟨lo, _, h⟩ := chooseWidth x
  refine ⟨by omega, ?_⟩
  rw [show width x - 1 + 25 = 24 + width x by omega, Nat.pow_add]
  exact (Nat.div_lt_iff_lt_mul (Nat.two_pow_pos (width x))).mp h

def samples (x s : Nat) : Nat :=
  let t := window x s / 2^lowCount s
  let sticky := decide (x % 2^baseBit s ≠ 0 ∨ window x s % 2^lowCount s ≠ 0)
  origin (s+1) + incremented t sticky

theorem magnitude (x : Nat) :
    samples x (width x - 1) = rounded x := by
  let s := width x - 1
  have e : s+1 = width x := (width_bound x).1.symm
  obtain ⟨word, sticky⟩ := extract x s (width_bound x).2
  change samples x s = rounded x
  unfold samples
  simp only [word, sticky]
  rw [guard_round x (2^s) (Nat.two_pow_pos s), ← Nat.pow_succ, e,
      show s.succ = width x from e]
  rfl

/-- Read two consecutive base-2^32 digits, and the OR of the lower digits. -/
def fromDigits (x s : Nat) : Nat :=
  let i := s / 32
  let w := digit x i + 2^32 * digit x (i+1)
  let sticky := decide (lowPrefix x i ≠ 0 ∨ w % 2^lowCount s ≠ 0)
  origin (s+1) + incremented (w / 2^lowCount s) sticky

theorem digits_round (x : Nat) :
    fromDigits x (width x - 1) = rounded x := by
  rw [← magnitude x]
  unfold fromDigits samples window baseBit
  simp only [digit_pair, ne_eq, lowPrefix_eq_zero_iff]

set_option exponentiation.threshold 600 in
theorem digit_bounds (x : Nat) (hx : x < 2^586) :
    4 ≤ (width x - 1)/32 ∧ (width x - 1)/32 + 1 < 19 := by
  have h : Nat.log2 x < 586 := by
    by_cases e : x = 0
    · have h0 := Nat.log2_le_self x
      omega
    exact (Nat.log2_lt e).mpr hx
  unfold width
  omega

#print axioms digits_round
#print axioms digit_bounds
#print axioms extract
#print axioms guard_round
#print axioms magnitude

end EmperorMathematics.Binary32
