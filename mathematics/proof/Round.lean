import Width
import Optimal

namespace EmperorMathematics.Binary32

/-- Nonnegative encoding on the grid extended beyond the last finite value. -/
def rounded (x : Nat) := candidate x (width x)

/-- Compare with every point on the extended grid, including both neighbors
    of a block transition. Magnitudes use the unit 2^(-298). -/
theorem nearest_even (x k : Nat) :
    loss x (rounded x) ≤ loss x k ∧
    (k ≠ rounded x → loss x k = loss x (rounded x) →
      rounded x % 2 = 0) := by
  obtain ⟨hd, hlo, hhi⟩ := chooseWidth x
  exact local_choice x (width x) hd hlo hhi k

private theorem point_le (i j : Nat) (h : i ≤ j) : point i ≤ point j := by
  rcases Nat.eq_or_lt_of_le h with e | lt
  · subst j
    exact Nat.le_refl _
  · exact Nat.le_of_lt (point_strict i j lt)

/-- An odd lower code loses an exact midpoint tie to its even successor. -/
theorem crosses_odd (x k : Nat) (odd : k % 2 = 1) :
    k+1 ≤ rounded x ↔ point k + point (k+1) ≤ 2*x := by
  have order := point_strict k (k+1) (by omega)
  constructor
  · intro h
    have a := point_le _ _ h
    have b := (nearest_even x k).1
    unfold loss at b
    omega
  · intro h
    by_cases lt : rounded x < k
    · have a := point_strict _ _ lt
      have b := (nearest_even x (k+1)).1
      unfold loss at b
      omega
    by_cases e : rounded x = k
    · have b := nearest_even x (k+1)
      rw [e] at b
      obtain ⟨b, t⟩ := b
      unfold loss at b t
      omega
    omega

set_option exponentiation.threshold 600 in
/-- First code mapped to infinity is 0x7f800000. -/
theorem overflow_iff (x : Nat) :
    2139095040 ≤ rounded x ↔ 2^426 - 2^401 ≤ x := by
  have edge : point 2139095039 + point 2139095040 = 2 * (2^426 - 2^401) := by
    decide +kernel
  have h := crosses_odd x 2139095039 (by decide)
  rw [edge] at h
  omega

/-- Zero is even and wins the lowest midpoint. -/
theorem rounds_to_zero (x : Nat) :
    rounded x = 0 ↔ x ≤ 2^148 := by
  have h0 : point 0 = 0 := by decide +kernel
  have h1 : point 1 = 2 * 2^148 := by decide +kernel
  constructor
  · intro h
    have a := (nearest_even x 1).1
    rw [h] at a
    unfold loss at a
    rw [h0,h1] at a
    omega
  · intro h
    by_cases hi : 1 < rounded x
    · have a := point_strict _ _ hi
      have b := (nearest_even x 0).1
      unfold loss at b
      omega
    have b := nearest_even x 0
    by_cases e : rounded x = 1
    · rw [e] at b
      obtain ⟨b, t⟩ := b
      unfold loss at b t
      omega
    omega

#print axioms point_strict
#print axioms grid
#print axioms chooseWidth
#print axioms nearest_even
#print axioms overflow_iff
#print axioms rounds_to_zero

end EmperorMathematics.Binary32
