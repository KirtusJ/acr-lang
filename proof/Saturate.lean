import Std

namespace Emperor.Saturate

def divisor (b : Nat) : Nat := if b = 0 then 1 else b

theorem formula (a b limit : Nat) (ha : a ≤ limit) :
    0 < divisor b ∧
    (limit / divisor b < a ↔ limit < a*b) ∧
    (if limit / divisor b < a then 0 else a)*b ≤ limit ∧
    (if limit / divisor b < a then limit else
      (if limit / divisor b < a then 0 else a)*b) = min (a*b) limit := by
  by_cases hb : b = 0
  · subst b
    simp [divisor, Nat.not_lt.mpr ha]
  · have hpos : 0 < b := Nat.pos_of_ne_zero hb
    have hd : divisor b = b := if_neg hb
    rw [hd]
    have hle : a ≤ limit / b ↔ a*b ≤ limit :=
      Nat.le_div_iff_mul_le hpos
    have hlt : limit / b < a ↔ limit < a*b := by
      rw [← Nat.not_le, ← Nat.not_le, hle]
    refine ⟨hpos, hlt, ?_⟩
    by_cases h : limit / b < a
    · have hm : limit ≤ a*b := Nat.le_of_lt (hlt.mp h)
      simp [h, Nat.min_eq_right hm]
    · have hm : a*b ≤ limit := hle.mp (Nat.le_of_not_lt h)
      simp [h, hm, Nat.min_eq_left hm]

abbrev maxWord : Nat := 18446744073709551615

structure State where
  r : Nat → Nat
  b : Nat → Bool

structure Cell where
  op : Nat
  x : Nat
  y : Nat
  z : Nat
  k : Nat

def State.write (s : State) (i v : Nat) : State :=
  {s with r := fun j => if j == i then v else s.r j}

def State.flag (s : State) (i : Nat) (v : Bool) : State :=
  {s with b := fun j => if j == i then v else s.b j}

/-- Only the opcodes of this register fragment, after validation.
    A checked arithmetic failure gives none. -/
def eval : List Cell → State → Option State
  | [], s => some s
  | c :: cs, s =>
    let v := s.r c.y
    let w := s.r c.z
    match c.op with
    | 0x01 => eval cs (s.write c.x c.k)
    | 0x02 => eval cs (s.write c.x v)
    | 0x03 => eval cs (s.write c.x (v % 2^32 + c.k * 2^32))
    | 0x12 => if v*w ≤ maxWord then eval cs (s.write c.x (v*w)) else none
    | 0x13 => if 0 < w then eval cs (s.write c.x (v / w)) else none
    | 0x20 => eval cs (s.flag c.x (v == w))
    | 0x21 => eval cs (s.flag c.x (decide (v < w)))
    | 0x22 => eval cs (s.write c.x (if s.b c.z then v else s.r c.x))
    | _ => none

def cells : List Cell := [
    ⟨1,4,0,0,4294967295⟩, ⟨3,4,4,0,4294967295⟩,
    ⟨1,5,0,0,0⟩, ⟨1,6,0,0,1⟩, ⟨0x20,1,1,5,0⟩,
    ⟨2,7,1,0,0⟩, ⟨0x22,7,6,1,0⟩, ⟨0x13,7,4,7,0⟩,
    ⟨0x21,0,7,0,0⟩, ⟨0x22,0,5,0,0⟩, ⟨0x12,0,0,1,0⟩,
    ⟨0x22,0,4,0,0⟩, ⟨2,1,5,0,0⟩, ⟨0x22,1,6,0,0⟩]

def results (s : State) : Nat × Nat × Bool := (s.r 0, s.r 1, s.b 0)

set_option maxRecDepth 8000 in
set_option maxHeartbeats 2000000 in
theorem saturating_product (s : State) (ha : s.r 0 ≤ maxWord) :
    (eval cells s).map results =
      some (min (s.r 0 * s.r 1) maxWord,
        if maxWord < s.r 0 * s.r 1 then 1 else 0,
        decide (maxWord < s.r 0 * s.r 1)) := by
  obtain ⟨hd, test, safe, result⟩ := formula (s.r 0) (s.r 1) maxWord ha
  have cap : 4294967295 % 2^32 + 4294967295 * 2^32 = maxWord := by decide
  unfold divisor at hd safe test result
  simp only [cells, eval, State.write, State.flag, reduceCtorEq, Nat.reduceBEq,
    Nat.reduceEqDiff, Bool.false_eq_true, ↓reduceIte, beq_iff_eq, decide_eq_true_eq]
  simp only [cap, hd, safe, ↓reduceIte]
  let over := maxWord / divisor (s.r 1) < s.r 0
  change some ((if over then maxWord else (if over then 0 else s.r 0)*s.r 1),
        (if over then 1 else 0 : Nat), decide over) = _
  unfold over divisor
  rw [result]
  simp only [test]

#print axioms formula
#print axioms saturating_product

def bytes (p : List Cell) : List Nat :=
  p.flatMap fun c =>
    [c.op, c.x, c.y, c.z, c.k % 256, c.k / 256 % 256,
     c.k / 65536 % 256, c.k / 16777216 % 256]

end Emperor.Saturate

/-- Host comparison only. Serialization is checked on the supplied file. -/
def main (args : List String) : IO Unit := do
  let [file] := args | throw (IO.userError "expected a library harness")
  let bs ← IO.FS.readBinFile file
  let expected := Emperor.Saturate.bytes Emperor.Saturate.cells
  let actual := ((bs.data.toList.drop 416).take 112).map UInt8.toNat
  unless expected.length == 112 && actual == expected do
    throw (IO.userError "saturating multiplication bytes differ")
  IO.println "14 cells match at 416"
