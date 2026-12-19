import Std
/- A partial semantics for the instructions used by two Emperor scalar kernels.
   The final #eval compares concrete bytes on disk. Validation, decoding of input
   words, finite fuel and the transfer to the assembly engine remain separate. -/
namespace Emperor.Direct

abbrev Word := BitVec 64
abbrev Input := Word → Option Word

structure State where
  r : Nat → Word
  b : Nat → Bool

def init : State := ⟨fun _ => 0, fun _ => false⟩

def State.set (s : State) (x : Nat) (v : Word) : State :=
  {s with r := fun j => if j == x then v else s.r j}

def State.test (s : State) (x : Nat) (p : Bool) : State :=
  {s with b := fun j => if j == x then p else s.b j}

inductive Answer where
| done (w : Word)
| requireFailed
| arithmetic
| invalid
deriving DecidableEq, Repr

structure Cell where
  op : Nat
  x : Nat
  y : Nat
  z : Nat
  k : Nat

def run (i : Input) : List Cell → State → Answer
| [], _ => .invalid
| c :: tail, s =>
  let x := c.x
  let v := s.r c.y
  let w := s.r c.z
  match c.op with
  | 0x00 => if tail.isEmpty then .done (s.r x) else .invalid
  | 0x01 => run i tail (s.set x (BitVec.ofNat 64 c.k))
  | 0x05 => match i v with
            | none => .invalid
            | some val => run i tail (s.set x val)
  | 0x10 => if decide (v+w < v) then .arithmetic else run i tail (s.set x (v+w))
  | 0x11 => if decide (v < w) then .arithmetic else run i tail (s.set x (v-w))
  | 0x15 => run i tail (s.set x (v &&& w))
  | 0x20 => run i tail (s.test x (v == w))
  | 0x21 => run i tail (s.test x (decide (v < w)))
  | 0x22 => run i tail (s.set x (if s.b c.z then v else s.r x))
  | 0x23 => if s.b x then run i tail s else .requireFailed
  | _ => .invalid

def reserve : List Cell := [
  ⟨5,1,0,0,0⟩, ⟨1,2,0,0,1⟩, ⟨0x20,0,1,0,0⟩, ⟨0x22,2,0,0,0⟩,
  ⟨0x11,3,1,2,0⟩, ⟨0x15,1,1,3,0⟩, ⟨0,1,0,0,0⟩]

def credit : List Cell := [
  ⟨5,1,0,0,0⟩, ⟨1,4,0,0,8⟩, ⟨5,2,4,0,0⟩, ⟨1,4,0,0,16⟩,
  ⟨5,3,4,0,0⟩, ⟨0x21,0,3,1,0⟩, ⟨0x22,5,1,0,0⟩,
  ⟨0x20,1,5,0,0⟩, ⟨0x23,1,0,0,0⟩, ⟨0x11,4,3,1,0⟩,
  ⟨0x21,0,4,2,0⟩, ⟨0x22,2,4,0,0⟩, ⟨0x10,1,1,2,0⟩, ⟨0,1,0,0,0⟩]

def one (m : Word) : Input := fun a => if a == 0 then some m else none
def three (r d c : Word) : Input := fun a =>
  if a == 0 then some r else if a == 8 then some d else if a == 16 then some c else none

def cleared (m : Word) := m &&& (m-1)

theorem reserveValue (m : Word) : run (one m) reserve init = .done (cleared m) := by
  let n : Word := if m == (0#64) then 0 else 1
  change (if decide (m < n) then .arithmetic else Answer.done (m &&& (m-n))) = _
  have h : ¬ m < n := by unfold n; simp only [beq_iff_eq]; bv_decide
  have e : m &&& (m-n) = cleared m := by unfold cleared n; simp only [beq_iff_eq]; bv_decide
  simp [h,e]

theorem lowest (m : Word) (h : m ≠ 0) :
    let r := cleared m
    let bit := m ^^^ r
    bit ≠ 0 ∧ bit &&& (bit-1) = 0 ∧ bit &&& m = bit ∧ m &&& (bit-1) = 0 := by
  unfold cleared
  bv_decide

theorem creditValue (r d c : Word) :
    run (three r d c) credit init =
    if c < r then .requireFailed else .done (if c-r < d then c else r+d) := by
  let selected : Word := if decide (c < r) then r else 0
  let used := if decide (c-r < d) then c-r else d
  change (if selected == 0#64 then
    if decide (c < r) then Answer.arithmetic else
    if decide (r + used < r) then Answer.arithmetic else Answer.done (r+used)
    else Answer.requireFailed) = _
  by_cases h : c < r
  · have hn : selected ≠ 0#64 := by unfold selected; bv_decide
    simp [hn,h]
  · have ez : selected = 0#64 := by unfold selected; bv_decide
    have safe : ¬ (r+used < r) := by unfold used; bv_decide
    have value : r+used = (if c-r < d then c else r+d) := by unfold used; bv_decide
    simp only [ez, beq_self_eq_true, ↓reduceIte, decide_eq_true_eq, h, safe]
    exact congrArg Answer.done value

theorem creditMath (r d c : Word) (hr : r ≤ c) :
    (if c-r < d then c else r+d).toNat = min (r.toNat + d.toNat) c.toNat := by
  have raw := r.isLt
  have cap := c.isLt
  rw [BitVec.le_def] at hr
  split
  · rename_i h
    rw [BitVec.lt_def, BitVec.toNat_sub] at h
    omega
  · rename_i h
    rw [BitVec.lt_def, BitVec.toNat_sub] at h
    rw [BitVec.toNat_add]
    omega

-- Serialization is used only to check the relation to the supplied files.
def byteList (ins : List Cell) (input : Nat) : List Nat :=
  [0xa7,0x43,0x52,0x1a,1,0,0,0,ins.length,0,input,0,0,0,0,0] ++
  ins.flatMap fun c => [c.op,c.x,c.y,c.z,c.k,0,0,0]

def verify (file : String) (ins : List Cell) (input : Nat) : IO Unit := do
  let bs ← IO.FS.readBinFile ("examples/direct/" ++ file)
  unless bs.data.toList.map UInt8.toNat == byteList ins input do
    throw <| IO.userError ("byte mismatch: " ++ file)
  IO.println s!"{file} {bs.size} bytes match"

#eval verify "reserve.acr" reserve 8
#eval verify "credit.acr" credit 24
#print axioms reserveValue
#print axioms lowest
#print axioms creditValue
#print axioms creditMath
end Emperor.Direct
