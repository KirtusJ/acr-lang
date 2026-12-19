import Std

/- Natural-number contract of the rank scan. No native-code refinement assumed. -/
namespace Rank

-- Count upper endpoints <= ticket, carrying the sum between pages.
def skip (t p : Nat) : List Nat → Nat
  | [] => 0
  | w :: ws => (if p + w ≤ t then 1 else 0) + skip t (p + w) ws

theorem append (t p : Nat) (xs ys : List Nat) :
    skip t p (xs ++ ys) = skip t p xs + skip t (p + xs.sum) ys := by
  induction xs generalizing p with
  | nil => simp [skip]
  | cons w ws ih => simp only [List.cons_append, skip, List.sum_cons, ih, Nat.add_assoc]

theorem past {t p : Nat} (h : t < p) (ws : List Nat) : skip t p ws = 0 := by
  induction ws generalizing p with
  | nil => rfl
  | cons w ws ih =>
    have h' : t < p+w := by omega
    simp [skip, Nat.not_le.mpr h', ih h']

theorem pad (t p : Nat) (xs : List Nat) (n : Nat) (h : t < p + xs.sum) :
    skip t p (xs ++ List.replicate n 0) = skip t p xs := by
  rw [append, past h, Nat.add_zero]

-- The first later upper endpoint exists. Its interval has nonzero width.
theorem hit {t p : Nat} (ws : List Nat) (lo : p ≤ t) (hi : t < p + ws.sum) :
    ∃ left w right, ws = left ++ w :: right ∧ left.length = skip t p ws ∧
      p + left.sum ≤ t ∧ t < p + left.sum + w ∧ 0 < w := by
  induction ws generalizing p with
  | nil => simp at hi; omega
  | cons w ws ih =>
    simp only [List.sum_cons] at hi
    by_cases c : p + w ≤ t
    · obtain ⟨l, v, r, eq, len, a, b, pos⟩ := ih c (by omega)
      refine ⟨w :: l, v, r, ?_, ?_, ?_, ?_, pos⟩
      · rw [eq, List.cons_append]
      · rw [List.length_cons, len, skip, if_pos c, Nat.add_comm]
      · simp only [List.sum_cons]; omega
      · simp only [List.sum_cons]; omega
    · have h : t < p+w := by omega
      exact ⟨[], w, ws, rfl, by simp [skip, c, past h], by simpa using lo,
             by simpa using h, by omega⟩

-- Conversely, any containing interval starts after exactly this many slots.
theorem unique (t p : Nat) (l : List Nat) (w : Nat) (r : List Nat)
    (lo : p+l.sum ≤ t) (hi : t < p+l.sum+w) :
    skip t p (l ++ w :: r) = l.length := by
  induction l generalizing p with
  | nil =>
    simp only [List.sum_nil, Nat.add_zero] at hi
    simp [skip, Nat.not_le.mpr hi, past hi]
  | cons a l ih =>
    simp only [List.sum_cons] at lo hi
    have h : p+a ≤ t := by omega
    rw [List.cons_append, skip, if_pos h, ih (p+a) (by omega) (by omega), List.length_cons,
        Nat.add_comm]

def checked (limit p : Nat) : List Nat → Option Nat
  | [] => some p
  | w :: ws => if p+w ≤ limit then checked limit (p+w) ws else none

theorem checked_iff (b p : Nat) (ws : List Nat) (h : p ≤ b) :
    checked b p ws = (if p+ws.sum ≤ b then some (p+ws.sum) else none) := by
  induction ws generalizing p with
  | nil => simp [checked, h]
  | cons w ws ih =>
    rw [checked, List.sum_cons, ← Nat.add_assoc]
    split
    · apply ih; assumption
    · rw [if_neg (by omega)]

-- A set flag survives each later addition.
theorem sticky (t p w : Nat) : (t < p ∨ t < p+w) ↔ t < p+w := by omega

-- Combined page transition. Failed checks are terminal.
def pages (b t p : Nat) : List (List Nat) → Option (Nat × Nat)
  | [] => some (p, 0)
  | ws :: rest => do
      let p' ← checked b p ws
      let (q, n) ← pages b t p' rest
      pure (q, skip t p ws + n)

theorem sum_append (xs ys : List Nat) : (xs ++ ys).sum = xs.sum + ys.sum := by
  induction xs with
  | nil => simp
  | cons x xs ih => simp [ih, Nat.add_assoc]

theorem zero_pad (n : Nat) : (List.replicate n (0 : Nat)).sum = 0 := by
  induction n with
  | zero => rfl
  | succ n ih => simp [List.replicate_succ, ih]

theorem compose (b t p : Nat) (ps : List (List Nat)) (h : p ≤ b) :
    pages b t p ps =
    if p + ps.flatten.sum ≤ b then some (p + ps.flatten.sum, skip t p ps.flatten)
    else none := by
  induction ps generalizing p with
  | nil => simp [pages, skip, h]
  | cons ws rest ih =>
    rw [pages, checked_iff b p ws h, List.flatten_cons, sum_append, ← Nat.add_assoc,
        append]
    by_cases ok : p + ws.sum ≤ b
    · rw [if_pos ok]
      change (do let (q, n) ← pages b t (p+ws.sum) rest; pure (q, skip t p ws + n)) = _
      rw [ih _ ok]
      split <;> rfl
    · rw [if_neg ok, if_neg (by omega)]
      rfl

-- All pages are physical slots. Only a final suffix may consist of padding.
theorem paged_rank (b t : Nat) (ws : List Nat) (ps : List (List Nat)) (n : Nat)
    (layout : ps.flatten = ws ++ List.replicate n 0)
    (valid : t < ws.sum) (fits : ws.sum ≤ b) :
    pages b t 0 ps = some (ws.sum, skip t 0 ws) := by
  rw [compose b t 0 ps (Nat.zero_le _), layout, pad _ _ _ _ (by omega)]
  simp [sum_append, zero_pad, fits]

#print axioms compose
#print axioms paged_rank
#print axioms hit
#print axioms unique
#print axioms checked_iff
end Rank
