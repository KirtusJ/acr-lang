import Std

/- Meaning of the reductions used by examples/gcd64.acr. -/
namespace ACR.Euclid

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

#print axioms descent
#print axioms ceiling
#print axioms invariant
#print axioms result
end ACR.Euclid
