import Std

/- Meaning of the reductions used by examples/gcd64.emp. -/
namespace Emperor.Euclid

def fibPair : Nat → Nat × Nat
  | 0 => (0, 1)
  | n+1 => let p := fibPair n; (p.2, p.1 + p.2)

-- At least n actual divisions can be performed before the divisor vanishes.
inductive Chain : Nat → Nat → Nat → Prop where
  | stop : Chain a b 0
  | step : b > 0 → Chain b (a % b) n → Chain a b (n+1)

theorem descent {a b n} (h : Chain a b n) (gt : b < a) :
    (fibPair n).1 ≤ b ∧ (fibPair n).2 ≤ a := by
  induction h with
  | stop => simp only [fibPair]; omega
  | @step b a n pos _ ih =>
    have bounds := ih (Nat.mod_lt a pos)
    have div := Nat.div_pos (Nat.le_of_lt gt) pos
    have one := Nat.mul_le_mul_left b (show 1 ≤ a / b from div)
    have eq := Nat.mod_add_div a b
    simp only [Nat.mul_one] at one
    simp only [fibPair]
    omega

theorem ceiling {a b} (hb : b < 2^64) : ¬ Chain a b 96 := by
  intro h
  cases h with
  | step pos rest =>
    have bound := (descent rest (Nat.mod_lt a pos)).2
    have enough : 2^64 < (fibPair 95).2 := by decide
    exact (Nat.not_le.mpr hb) (Nat.le_trans (Nat.le_of_lt enough) bound)

-- A counted loop with zero divisor leaves both registers unchanged.
def loop : Nat → Nat → Nat → Nat × Nat
  | 0, a, b => (a, b)
  | n+1, a, b => if b = 0 then (a, b) else loop n b (a % b)

theorem nonzero {n a b} (h : (loop n a b).2 ≠ 0) : Chain a b n := by
  induction n generalizing a b with
  | zero => exact .stop
  | succ n ih =>
    by_cases e : b = 0
    · simp [loop, e] at h
    · simp only [loop, if_neg e] at h
      exact .step (Nat.pos_of_ne_zero e) (ih h)

theorem invariant (n a b : Nat) :
    Nat.gcd (loop n a b).1 (loop n a b).2 = Nat.gcd a b := by
  induction n generalizing a b with
  | zero => rfl
  | succ n ih =>
    simp only [loop]
    split
    · rfl
    · rw [ih, Nat.gcd_comm a b, Nat.gcd_rec b a, Nat.gcd_comm (a % b) b]

theorem result (a b : Nat) (hb : b < 2^64) :
    loop 96 a b = (Nat.gcd a b, 0) := by
  have h : (loop 96 a b).2 = 0 := by
    exact Classical.byContradiction (fun hn => ceiling hb (nonzero hn))
  have g := invariant 96 a b
  rw [h, Nat.gcd_zero_right] at g
  exact Prod.ext g h

-- Sharpen the index by using the final nonzero division. Its strictly
-- decreasing pair has b ≥ 1 and a ≥ 2, ruling out one more step.
theorem strictDescent {n a b} (h : Chain a b (n+1)) (gt : b < a) :
    (fibPair (n+1)).2 ≤ b ∧ (fibPair (n+2)).2 ≤ a := by
  induction n generalizing a b with
  | zero =>
    cases h with
    | step pos _ =>
      change 1 ≤ b ∧ 2 ≤ a
      omega
  | succ n ih =>
    cases h with
    | step pos rest =>
      obtain ⟨u,v⟩ := ih rest (Nat.mod_lt a pos)
      have div := Nat.div_pos (Nat.le_of_lt gt) pos
      have one := Nat.mul_le_mul_left b (show 1 ≤ a / b from div)
      have eq := Nat.mod_add_div a b
      simp only [Nat.mul_one] at one
      refine ⟨v, ?_⟩
      change (fibPair (n+1)).2 + (fibPair (n+2)).2 ≤ a
      exact Nat.le_trans (Nat.add_le_add u v) (by omega)

theorem no93 {a b} (hb : b < 2^64) : ¬ Chain a b 93 := by
  intro h
  cases h with
  | step pos rest =>
    have bound := (strictDescent (n := 91) rest (Nat.mod_lt a pos)).2
    have enough : 2^64 < (fibPair 93).2 := by decide
    exact (Nat.not_le.mpr hb) (Nat.le_trans (Nat.le_of_lt enough) bound)

theorem result92 (a b : Nat) (hb : b < 2^64) :
    loop 92 a b = (Nat.gcd a b, 0) := by
  have h : (loop 92 a b).2 = 0 := by
    apply Classical.byContradiction
    intro nz
    have extend : ∀ n x y, (loop n x y).2 ≠ 0 → Chain x y (n+1) := by
      intro n
      induction n with
      | zero =>
        intro x y r
        exact .step (Nat.pos_of_ne_zero (show y ≠ 0 from r)) .stop
      | succ n ih =>
        intro x y r
        by_cases e : y = 0
        · simp [loop, e] at r
        · simp only [loop, if_neg e] at r
          exact .step (Nat.pos_of_ne_zero e) (ih _ _ r)
    exact no93 hb (extend 92 a b nz)
  have g := invariant 92 a b
  rw [h, Nat.gcd_zero_right] at g
  exact Prod.ext g h

set_option maxRecDepth 4096 in
theorem worstPair :
    let a := 7540113804746346429
    let b := 12200160415121876738
    a < 2^64 ∧ b < 2^64 ∧ loop 91 a b = (2,1) ∧ loop 92 a b = (1,0) := by
  decide

#print axioms strictDescent
#print axioms no93
#print axioms result92
#print axioms worstPair
#print axioms descent
#print axioms ceiling
#print axioms invariant
#print axioms result
end Emperor.Euclid
