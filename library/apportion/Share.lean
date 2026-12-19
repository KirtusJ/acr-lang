import Std

namespace Share

theorem monoDiv {a b c : Nat} (h : a ≤ b) : a / c ≤ b / c := by
  by_cases z : c = 0
  · simp [z]
  · exact (Nat.le_div_iff_mul_le (by omega : 0 < c)).mpr
      (Nat.le_trans (Nat.div_mul_le_self a c) h)

def boundary (b n p : Nat) := b*p/n

def chunks (b n p : Nat) : List Nat → List Nat
  | [] => []
  | w :: ws => (boundary b n (p+w) - boundary b n p) :: chunks b n (p+w) ws

theorem telescopes (b n p : Nat) (ws : List Nat) :
    (chunks b n p ws).sum + boundary b n p = boundary b n (p + ws.sum) := by
  induction ws generalizing p with
  | nil => simp [chunks]
  | cons w ws ih =>
    have h : boundary b n p ≤ boundary b n (p+w) :=
      monoDiv (Nat.mul_le_mul_left b (by omega))
    rw [chunks, List.sum_cons, List.sum_cons, ← Nat.add_assoc, ← ih (p+w)]
    omega

theorem conserved (b : Nat) (ws : List Nat) (h : 0 < ws.sum) :
    (chunks b ws.sum 0 ws).sum = b := by
  have a := telescopes b ws.sum 0 ws
  simpa [boundary, Nat.mul_div_cancel _ h] using a

theorem debit_bound (r n d : Nat) (h : 0 < n) : r*n/(n+d) ≤ r := by
  have h' : 0 < n+d := by omega
  calc
    _ ≤ r*(n+d)/(n+d) := monoDiv (Nat.mul_le_mul_left r (by omega))
    _ = r := Nat.mul_div_cancel _ h'

theorem product_bound {r n d x limit : Nat} (h : 0 < n) (endpoint : x ≤ n)
    (fits : r*n ≤ limit) : (r*n/(n+d))*x ≤ limit := by
  exact Nat.le_trans (Nat.mul_le_mul (debit_bound r n d h) endpoint) fits

def distribute (r : Nat) : List (List Nat × Nat) → Nat × Nat
  | [] => (0,r)
  | (ws,d) :: rest =>
    let n := ws.sum
    let b := r*n/(n+d)
    let tail := distribute (r-b) rest
    ((chunks b n 0 ws).sum + tail.1, tail.2)

theorem balance (r : Nat) (rows : List (List Nat × Nat))
    (valid : ∀ row ∈ rows, 0 < row.1.sum) :
    (distribute r rows).1 + (distribute r rows).2 = r := by
  induction rows generalizing r with
  | nil => simp [distribute]
  | cons row rest ih =>
    rcases row with ⟨ws,d⟩
    have h : 0 < ws.sum := valid (ws,d) (by simp)
    have h' := debit_bound r ws.sum d h
    have ht := ih (r - r * ws.sum / (ws.sum + d)) (fun x hx => valid x (by simp [hx]))
    simp only [distribute, conserved _ ws h]
    omega

#print axioms balance
#print axioms product_bound
end Share
