import Std

namespace EmperorMathematics.Binary32

def point (k : Nat) : Nat :=
  if k < 8388608 then k * 2^149
  else (8388608 + k % 8388608) * 2^(148 + k / 8388608)

def origin (d : Nat) : Nat := (d-149)*8388608

private theorem grid_formula (d q : Nat) (hd : 149 ≤ d)
    (hlo : d = 149 ∨ 8388608 ≤ q) (hhi : q ≤ 16777216) :
    point (origin d + q) = q * 2^d := by
  -- Below the first normal encoding, only d = 149 is admissible.
  by_cases hs : q < 8388608
  · have hd' : d = 149 := by omega
    subst d
    have hz : origin 149 = 0 := by rfl
    rw [hz, Nat.zero_add, point, if_pos hs]
  have hk : ¬ (origin d + q < 8388608) := by
    unfold origin
    omega
  rw [point, if_neg hk]
  by_cases he : q = 16777216
  · -- The inclusive upper endpoint belongs to the next encoding block.
    have hr : (origin d + q) % 8388608 = 0 := by
      unfold origin
      omega
    have hx : 148 + (origin d + q) / 8388608 = d + 1 := by
      unfold origin
      omega
    rw [hr, hx, he, Nat.add_zero, Nat.pow_succ,
        Nat.mul_comm (2^d) 2, ← Nat.mul_assoc] <;> rfl
  · -- All remaining normal encodings stay in the current block.
    have hr : 8388608 + (origin d + q) % 8388608 = q := by
      unfold origin
      omega
    have hx : 148 + (origin d + q) / 8388608 = d := by
      unfold origin
      omega
    rw [hr, hx]

private theorem grid_step (d q : Nat) (hd : 149 ≤ d)
    (hlo : d = 149 ∨ 8388608 ≤ q) (hhi : q < 16777216) :
    point (origin d + q) < point (origin d + q + 1) := by
  have hlo' : d = 149 ∨ 8388608 ≤ q + 1 := by omega
  have hhi' : q + 1 ≤ 16777216 := by omega
  rw [Nat.add_assoc,
      grid_formula d q hd hlo (by omega),
      grid_formula d (q + 1) hd hlo' hhi']
  exact Nat.mul_lt_mul_of_pos_right (Nat.lt_succ_self q)
    (Nat.pow_pos (by decide : 0 < 2))

private theorem point_step (i : Nat) : point i < point (i + 1) := by
  by_cases hi : i < 8388608
  · -- The first grid includes the transition to the first normal.
    have h := grid_step 149 i (by decide) (Or.inl rfl) (by omega)
    have hz : origin 149 = 0 := by rfl
    rw [hz, Nat.zero_add] at h
    exact h
  · -- Recover a grid coordinate directly from the encoding index.
    have hd : 149 ≤ 148 + i / 8388608 := by omega
    have hlo : 8388608 ≤ 8388608 + i % 8388608 := by omega
    have hhi : 8388608 + i % 8388608 < 16777216 := by omega
    have he :
        origin (148 + i / 8388608) + (8388608 + i % 8388608) = i := by
      unfold origin
      omega
    have h := grid_step (148 + i / 8388608) (8388608 + i % 8388608)
      hd (Or.inr hlo) hhi
    rw [he] at h
    exact h

theorem point_strict (i j : Nat) (h : i < j) : point i < point j := by
  induction j with
  | zero => omega
  | succ j ih =>
    by_cases he : i = j
    · subst j
      exact point_step i
    · exact Nat.lt_trans (ih (by omega)) (point_step j)

theorem grid (d q : Nat) (hd : 149 ≤ d)
    (hlo : d = 149 ∨ 8388608 ≤ q) (hhi : q ≤ 16777216) :
    point (origin d + q) = q * 2^d := by
  exact grid_formula d q hd hlo hhi

end EmperorMathematics.Binary32
