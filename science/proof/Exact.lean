import Carry

/- A signed mathematical interpretation of the fixed-width digit algorithm. -/
namespace ExactDot
set_option exponentiation.threshold 650
set_option maxRecDepth 2800
open DigitAccumulator

def U : Nat := 2^554
def M : Nat := 65536^37

def encode (x : Int) : Nat :=
  if x < 0 then (M + x).toNat else x.toNat

def decode (h : Nat) : Int :=
  if h < 2^591 then (h : Int) else (h : Int) - M

def Fits (x : Int) : Prop :=
  -(2^591) ≤ x ∧ x < 2^591

theorem signed (x : Int) (hx : Fits x) :
    encode x < M ∧ decode (encode x) = x := by
  unfold Fits at hx
  unfold decode encode M
  split <;> split <;> omega

/-- A product of two unsigned significands shifted by the combined exponent. -/
structure Term where
  negative : Bool
  a : Nat
  b : Nat
  shift : Nat
  ha : a < 2^24
  hb : b < 2^24
  he : shift ≤ 506

def Term.mag (t : Term) := t.a * t.b * 2^t.shift
def Term.value (t : Term) : Int := if t.negative then -(t.mag : Int) else (t.mag : Int)

theorem size (t : Term) : t.mag < U := by
  have a := t.ha
  have b := t.hb
  have e := Nat.pow_le_pow_right (by decide : 0 < 2) t.he
  unfold Term.mag
  calc
    _ ≤ (16777215 * 16777215) * 2^506 :=
      Nat.mul_le_mul (Nat.mul_le_mul (by omega) (by omega)) e
    _ < U := by decide

theorem range (t : Term) : -(U:Int) ≤ t.value ∧ t.value ≤ (U:Int) := by
  have h := size t
  unfold Term.value
  split <;> omega

theorem one (t : Term) (x : Int) (h : Fits x) (h' : Fits (x+t.value)) :
    update t.negative (encode x) t.mag = encode (x+t.value) := by
  have a := (signed x h).1
  have b := size t
  have b' : t.mag < M := Nat.lt_trans b (by decide)
  obtain ⟨hv,hk,hbal⟩ := run_spec t.negative 37 (encode x) t.mag 0 (by decide)
  unfold M at a b'
  rw [Nat.mod_eq_of_lt a, Nat.mod_eq_of_lt b'] at hbal
  unfold update
  let r := run t.negative 37 (encode x) t.mag 0
  change r.value < 65536^37 at hv
  change r.flag ≤ 1 at hk
  change Balance t.negative (65536^37) (encode x) t.mag 0 r at hbal
  change r.value = _
  unfold Balance at hbal
  unfold Fits at h
  unfold Fits Term.value at h'
  unfold Term.value
  unfold encode M at hbal ⊢
  rcases (show r.flag = 0 ∨ r.flag = 1 by omega) with hf | hf <;>
    cases hb : t.negative <;> by_cases hx : x < 0 <;>
      simp only [hf, hb, hx, if_true, if_false, Bool.false_eq_true, Nat.mul_zero,
        Nat.mul_one] at hbal h' ⊢ <;> split <;> omega

def envelope (k : Nat) (s : Int) := -((k: Int)*U) ≤ s ∧ s ≤ (k:Int)*U

theorem fit (k : Nat) (s : Int) (hk : k < 2^32) (hs : envelope k s) :
    Fits s := by
  unfold envelope U at hs
  unfold Fits
  omega

def process : List Term → Nat → Nat
  | [], a => a
  | t::ts, a => process ts (update t.negative a t.mag)

def sum : List Term → Int
  | [] => 0
  | t::ts => t.value + sum ts

theorem stream (ts : List Term) (k : Nat) (s : Int)
    (hs : envelope k s) (hk : k+ts.length < 2^32) :
    process ts (encode s) = encode (s + sum ts) ∧
    envelope (k+ts.length) (s + sum ts) := by
  induction ts generalizing k s with
  | nil => simpa [process, sum] using hs
  | cons t ts ih =>
      rw [List.length_cons] at hk
      have en : envelope (k+1) (s+t.value) := by
        have h := range t
        unfold envelope U at hs ⊢
        unfold U at h
        omega
      have hh := ih (k+1) (s+t.value) en (by omega)
      rw [process, one t s (fit k _ (by omega) hs) (fit (k+1) _ (by omega) en)]
      simp only [sum, List.length_cons]
      rw [← Int.add_assoc, show k + (ts.length + 1) = k + 1 + ts.length by omega]
      exact hh

theorem exact_result (ts : List Term) (h : ts.length < 2^32) :
    decode (process ts 0) = sum ts := by
  have p := stream ts 0 0 (by simp [envelope]) (by omega)
  simp only [Nat.zero_add, Int.zero_add] at p
  rw [show (0:Nat) = encode 0 by decide, p.1]
  exact (signed _ (fit _ _ h p.2)).2

#print axioms exact_result
end ExactDot
