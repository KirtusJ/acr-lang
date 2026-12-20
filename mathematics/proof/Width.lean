import Std

namespace EmperorMathematics.Binary32

def width (x : Nat) := max 149 (Nat.log2 x - 23)

theorem chooseWidth (x : Nat) :
    149 ≤ width x ∧
    (width x = 149 ∨ 8388608 ≤ x / 2^(width x)) ∧
    x / 2^(width x) < 16777216 := by
  by_cases hx : x = 0
  · subst x
    have hz := Nat.log2_le_self 0
    simp only [width, Nat.zero_div]
    omega
  have hlog (k : Nat) : Nat.log2 x < k ↔ x < 2 ^ k :=
    Nat.log2_lt hx
  have hp : 0 < 2 ^ width x :=
    Nat.two_pow_pos _
  refine ⟨?_, ?_, ?_⟩
  · unfold width
    omega
  · by_cases hw : width x = 149
    · exact Or.inl hw
    · right
      have hl : 23 + width x ≤ Nat.log2 x := by
        unfold width at hw ⊢
        omega
      apply (Nat.le_div_iff_mul_le hp).mpr
      change 2 ^ 23 * 2 ^ width x ≤ x
      rw [← Nat.pow_add]
      exact Nat.le_of_not_gt (fun h =>
        (Nat.not_lt_of_ge hl) ((hlog (23 + width x)).mpr h))
  · have hu : Nat.log2 x < 24 + width x := by
      unfold width
      omega
    apply (Nat.div_lt_iff_lt_mul hp).mpr
    change x < 2 ^ 24 * 2 ^ width x
    rw [← Nat.pow_add]
    exact (hlog (24 + width x)).mp hu

end EmperorMathematics.Binary32
