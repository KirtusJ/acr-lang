import Std

namespace EmperorMathematics.NearestEven

/-- Absolute distance from x to the multiple d * k. -/
def distance (x d k : Nat) : Nat :=
  (x - d * k) + (d * k - x)

/-- Select an index from a quotient, remainder and positive step. -/
def pick (q r d : Nat) : Nat :=
  if 2 * r < d ∨ (2 * r = d ∧ q % 2 = 0) then
    q
  else
    q + 1

/-- Round x / d to the nearest integer, breaking ties toward even. -/
def roundIndex (x d : Nat) : Nat :=
  pick (x / d) (x % d) d

theorem exact (x d : Nat) (hd : 0 < d) (h : x % d = 0) :
    roundIndex x d = x / d := by
  simp [roundIndex, pick, h, hd]

theorem midpoint (q r d : Nat) (h : 2 * r = d) :
    pick q r d = (if q % 2 = 0 then q else q + 1) := by
  simp [pick, h]

theorem carry (q r d : Nat) (h : d < 2 * r) :
    pick q r d = q + 1 := by
  unfold pick
  split <;> omega

/-- Correctness for any valid quotient-remainder decomposition. -/
theorem pick_spec (x d q r : Nat)
    (hd : 0 < d)
    (hx : r + d * q = x)
    (hr : r < d)
    (k : Nat) :
    distance x d (pick q r d) ≤ distance x d k ∧
    (k ≠ pick q r d →
     distance x d k = distance x d (pick q r d) →
     pick q r d % 2 = 0) := by
  have hn : d * (q + 1) = d * q + d :=
    Nat.mul_succ d q

  -- Distances to the two adjacent indices.
  have hlo : distance x d q = r := by
    unfold distance
    omega
  have hhi : distance x d (q + 1) = d - r := by
    unfold distance
    omega

  -- The selected distance is no larger than either.
  have hbest :
      distance x d (pick q r d) ≤ r ∧
      distance x d (pick q r d) ≤ d - r := by
    unfold pick
    split <;> omega

  -- Every index strictly below q is strictly worse.
  by_cases hl : k < q
  · have hm : d * k < d * q :=
      Nat.mul_lt_mul_of_pos_left hl hd
    have hw : r < distance x d k := by
      unfold distance
      omega
    omega

  -- Every index strictly above q + 1 is strictly worse.
  by_cases hu : q + 1 < k
  · have hm : d * (q + 1) < d * k :=
      Nat.mul_lt_mul_of_pos_left hu hd
    have hw : d - r < distance x d k := by
      unfold distance
      omega
    omega

  -- Only the adjacent indices remain, including the midpoint case.
  have hk : k = q ∨ k = q + 1 := by omega
  rcases hk with h | h <;> subst k <;>
    unfold pick <;> split <;> omega

/-- Global distance minimality and evenness in every distinct tie. -/
theorem roundIndex_spec (x d : Nat) (hd : 0 < d) (k : Nat) :
    distance x d (roundIndex x d) ≤ distance x d k ∧
    (k ≠ roundIndex x d →
     distance x d k = distance x d (roundIndex x d) →
     roundIndex x d % 2 = 0) := by
  unfold roundIndex
  exact pick_spec x d (x / d) (x % d)
    hd (Nat.mod_add_div x d) (Nat.mod_lt x hd) k

end EmperorMathematics.NearestEven

-- Dependency checks.
#print axioms EmperorMathematics.NearestEven.exact
#print axioms EmperorMathematics.NearestEven.midpoint
#print axioms EmperorMathematics.NearestEven.carry
#print axioms EmperorMathematics.NearestEven.pick_spec
#print axioms EmperorMathematics.NearestEven.roundIndex_spec
