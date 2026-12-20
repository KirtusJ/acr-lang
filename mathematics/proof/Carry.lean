import Std

namespace DigitAccumulator

/-- The low digits as a natural number, and the outgoing carry or borrow. -/
structure Result where
  value : Nat
  flag  : Nat

/-- The temporary unsigned integer before digit extraction. -/
def total (sub : Bool) (a b c : Nat) : Nat :=
  if sub then 65536 + a - b - c
  else a + b + c

/-- One base-65536 digit operation. -/
def step (sub : Bool) (a b c : Nat) : Result :=
  let t := total sub a b c
  { value := t % 65536
    flag  := if sub then 1 - t / 65536 else t / 65536 }

/--
Exact conservation at modulus m.
Addition satisfies value + m * flag = x + p + c.
Subtraction satisfies value + p + c = x + m * flag.
-/
def Balance (sub : Bool) (m x p c : Nat) (r : Result) : Prop :=
  if sub then
    r.value + p + c = x + m * r.flag
  else
    r.value + m * r.flag = x + p + c

/--
Bounds and conservation for a single digit.

The subtraction identity for t establishes that natural-number
subtraction did not truncate either subtraction in the temporary.
-/
theorem step_spec (sub : Bool) (a b c : Nat)
    (ha : a < 65536) (hb : b < 65536) (hc : c ≤ 1) :
    let t := total sub a b c
    let d := step sub a b c
    t < 131072 ∧
    t / 65536 ≤ 1 ∧
    (sub = true → t + b + c = 65536 + a) ∧
    d.value < 65536 ∧
    d.flag ≤ 1 ∧
    Balance sub 65536 a b c d := by
  cases sub <;> simp [total, step, Balance] <;> omega

/--
Process exactly n digits, least significant first.
The terminal flag is retained for the conservation theorem.
-/
def run (sub : Bool) : Nat → Nat → Nat → Nat → Result
  | 0, _, _, c =>
      { value := 0, flag := c }
  | n + 1, x, p, c =>
      let d := step sub (x % 65536) (p % 65536) c
      let r := run sub n (x / 65536) (p / 65536) d.flag
      { value := d.value + 65536 * r.value
        flag  := r.flag }

/-- Split a residue into its low digit and its remaining digits. -/
private theorem split_low (x m : Nat) :
    x % (65536 * m) =
      x % 65536 + 65536 * ((x / 65536) % m) := by
  have h := Nat.mod_add_div x (65536 * m)
  rw [← Nat.div_div_eq_div_mul, Nat.mul_assoc] at h
  have h₁ := Nat.mod_add_div x 65536
  have h₂ := Nat.mod_add_div (x / 65536) m
  omega

/-- Joining a valid low digit to a valid high part preserves the bound. -/
private theorem join_bound {a v m : Nat}
    (ha : a < 65536) (hv : v < m) :
    a + 65536 * v < 65536 * m := by
  omega

/--
Compose the low-digit conservation equation with the conservation
equation for the remaining digits. The internal flag cancels.
-/
private theorem join_balance
    {sub : Bool} {m a b c u v : Nat} {d r : Result}
    (hd : Balance sub 65536 a b c d)
    (hr : Balance sub m u v d.flag r) :
    Balance sub (65536 * m)
      (a + 65536 * u) (b + 65536 * v) c
      { value := d.value + 65536 * r.value
        flag  := r.flag } := by
  cases sub <;>
    simp [Balance, Nat.mul_assoc] at hd hr ⊢ <;>
    omega

/--
Exact conservation for every digit count, including zero.

Only the low n digits of each input participate. No upper bound on
either input is required. The incoming flag must be zero or one.
-/
theorem run_spec (sub : Bool) (n x p c : Nat) (hc : c ≤ 1) :
    (run sub n x p c).value < 65536 ^ n ∧
    (run sub n x p c).flag ≤ 1 ∧
    Balance sub (65536 ^ n)
      (x % (65536 ^ n)) (p % (65536 ^ n)) c
      (run sub n x p c) := by
  induction n generalizing x p c with
  | zero =>
      cases sub <;> simp [run, Balance, hc, Nat.mod_one]
  | succ n ih =>
      have ha : x % 65536 < 65536 := Nat.mod_lt _ (by decide)
      have hb : p % 65536 < 65536 := Nat.mod_lt _ (by decide)
      obtain ⟨_, _, _, hd, hf, he⟩ :=
        step_spec sub (x % 65536) (p % 65536) c ha hb hc
      obtain ⟨hr, hk, hbal⟩ :=
        ih (x / 65536) (p / 65536) _ hf
      have hm : (65536 : Nat) ^ (n + 1) = 65536 * 65536 ^ n := by
        rw [Nat.pow_succ, Nat.mul_comm]
      rw [run, hm, split_low x (65536 ^ n), split_low p (65536 ^ n)]
      exact ⟨join_bound hd hr, hk, join_balance he hbal⟩

/-- A zero-or-one multiple of the modulus does not change a residue. -/
private theorem discard_flag {v m k : Nat}
    (hv : v < m) (hk : k ≤ 1) :
    (v + m * k) % m = v := by
  rcases (show k = 0 ∨ k = 1 by omega) with h | h
  · rw [h, Nat.mul_zero, Nat.add_zero, Nat.mod_eq_of_lt hv]
  · rw [h, Nat.mul_one, Nat.add_mod_right, Nat.mod_eq_of_lt hv]

/--
Recover the unsigned subtraction residue from exact conservation.
Adding m before subtracting avoids a truncated natural subtraction.
-/
private theorem subtraction_residue {v m k u w : Nat}
    (hv : v < m) (hk : k ≤ 1)
    (h : v + w = u + m * k) :
    v = (u + m - w) % m := by
  rcases (show k = 0 ∨ k = 1 by omega) with hk₀ | hk₁
  · rw [hk₀, Nat.mul_zero] at h
    have e : u + m - w = v + m := by omega
    rw [e, Nat.add_mod_right, Nat.mod_eq_of_lt hv]
  · rw [hk₁, Nat.mul_one] at h
    have e : u + m - w = v := by omega
    rw [e, Nat.mod_eq_of_lt hv]

/-- Addition with initial carry zero and discarded final carry. -/
theorem add_mod (n x p : Nat) :
    (run false n x p 0).value = (x + p) % (65536 ^ n) := by
  obtain ⟨hv, hk, h⟩ := run_spec false n x p 0 (by decide)
  simp [Balance] at h
  rw [Nat.add_mod x p, ← h]
  exact (discard_flag hv hk).symm

/--
Subtraction with initial borrow zero and discarded final borrow.
The right side is the canonical natural representative of x - p
modulo 65536^n, without using truncated subtraction on x and p.
-/
theorem sub_mod (n x p : Nat) :
    (run true n x p 0).value =
      (x % (65536 ^ n) + 65536 ^ n - p % (65536 ^ n)) %
        (65536 ^ n) := by
  obtain ⟨hv, hk, h⟩ := run_spec true n x p 0 (by decide)
  simp [Balance] at h
  exact subtraction_residue hv hk h

/-- The unsigned encoding obtained after discarding the final flag. -/
def update (sub : Bool) (x p : Nat) : Nat :=
  (run sub 37 x p 0).value

theorem update_add (x p : Nat) :
    update false x p = (x + p) % (65536 ^ 37) := by
  exact add_mod 37 x p

theorem update_sub (x p : Nat) :
    update true x p =
      (x % (65536 ^ 37) + 65536 ^ 37 - p % (65536 ^ 37)) %
        (65536 ^ 37) := by
  exact sub_mod 37 x p

theorem update_bound (sub : Bool) (x p : Nat) :
    update sub x p < 65536 ^ 37 := by
  exact (run_spec sub 37 x p 0 (by decide)).1

end DigitAccumulator

#print axioms DigitAccumulator.run_spec
#print axioms DigitAccumulator.add_mod
#print axioms DigitAccumulator.sub_mod
