import Std

/- Independent subset model for a single artifact. Missing decodings are outside
   the claim. A model result is a full byte string, including failure reports.
   No filesystem, native evaluation or x86 semantics in this module. -/
namespace Emperor.Reserve

abbrev Bytes := List UInt8

def image : Bytes := [
  0xa7,0x43,0x52,0x1a, 1,0,0,0, 7,0,8,0, 0,0,0,0,
  0x05,1,0,0, 0,0,0,0,
  0x01,2,0,0, 1,0,0,0,
  0x20,0,1,0, 0,0,0,0,
  0x22,2,0,0, 0,0,0,0,
  0x11,3,1,2, 0,0,0,0,
  0x15,1,1,3, 0,0,0,0,
  0x00,1,0,0, 0,0,0,0]

def le : Bytes → Nat
| [] => 0
| b :: rest => b.toNat + 256 * le rest

def put : Nat → Nat → Bytes
| 0, _ => []
| k+1, v => v.toUInt8 :: put k (v / 256)

theorem le_lt (xs : Bytes) : le xs < 256 ^ xs.length := by
  induction xs with
  | nil => decide
  | cons b bs ih =>
    have bound : b.toNat < 256 := b.toBitVec.isLt
    rw [le, List.length_cons, Nat.pow_succ]
    omega

@[simp] theorem put_length (k v : Nat) : (put k v).length = k := by
  induction k generalizing v <;> simp [put, *]

theorem read_put (k v : Nat) (h : v < 256 ^ k) : le (put k v) = v := by
  induction k generalizing v with
  | zero => simp [put,le] at *; omega
  | succ k ih =>
    rw [Nat.pow_succ] at h
    rw [put, le, ih _ (by omega)]
    change v % 256 + 256 * (v / 256) = v
    exact Nat.mod_add_div v _

inductive Instr
| finish (x : Nat)
| imm (x k : Nat)
| load (x y : Nat)
| eq (x y z : Nat)
| select (x y z : Nat)
| sub (x y z : Nat)
| band (x y z : Nat)
deriving DecidableEq, Repr

def cell (last : Bool) (bytes : Bytes) : Option Instr := do
  let [a,b,c,d,i,j,k,l] := bytes | none
  let x := b.toNat
  let y := c.toNat
  let z := d.toNat
  let v := le [i,j,k,l]
  let op := a.toNat
  guard ((op == 0) == last)
  guard (x < 16 && y < 16 && z < 16)
  guard (op == 1 || v == 0)
  match op with
  | 0 => guard (y == 0 && z == 0); return .finish x
  | 1 => guard (y == 0 && z == 0); return .imm x v
  | 5 => guard (z == 0); return .load x y
  | 0x20 => guard (x < 8); return .eq x y z
  | 0x22 => guard (z < 8); return .select x y z
  | 0x11 => return .sub x y z
  | 0x15 => return .band x y z
  | _ => none

def cells : Nat → Bytes → Option (List Instr)
| 0, xs => if xs.isEmpty then some [] else none
| n+1, xs => do
  let head ← cell (n == 0) (xs.take 8)
  let tail ← cells n (xs.drop 8)
  return head :: tail

def decode (xs : Bytes) : Option (Nat × List Instr) := do
  guard (xs.take 8 == [0xa7,0x43,0x52,0x1a,1,0,0,0])
  let n := le ((xs.drop 8).take 2)
  let len := le ((xs.drop 10).take 2)
  guard ((xs.drop 12).take 4 == [0,0,0,0])
  guard (0 < n && n ≤ 1024 && len ≤ 256 && xs.length == 16 + 8*n)
  return (len, ← cells n (xs.drop 16))

def code : List Instr := [.load 1 0, .imm 2 1, .eq 0 1 0, .select 2 0 0,
                          .sub 3 1 2, .band 1 1 3, .finish 1]

theorem decoded : decode image = some (8, code) := by decide

abbrev Reg := Nat → Nat
abbrev Pred := Nat → Bool

def upd {α : Type} (r : Nat → α) (x : Nat) (v : α) : Nat → α :=
  fun j => if j == x then v else r j

structure Result where
  status : Nat
  offset : Nat
  steps : Nat
  value : Nat
deriving DecidableEq, Repr

def noneOffset : Nat := 4294967295

def Result.bytes (r : Result) : Bytes :=
  put 4 r.status ++ put 4 r.offset ++ put 4 r.steps ++ put 4 0 ++
  put 8 r.value ++ List.replicate 264 0

theorem resultLength (r : Result) : r.bytes.length = 288 := by
  simp only [Result.bytes, List.length_append, put_length, List.length_replicate]

def exec (xs : Bytes) : List Instr → Nat → Nat → Reg → Pred → Result
| [], _, i, _, _ => ⟨10,16+8*i,0,0⟩
| _ :: _, 0, i, _, _ => ⟨32,16+8*i,i,0⟩
| step :: rest, f+1, i, r, b =>
  let more := exec xs rest f (i+1)
  match step with
  | .finish x => ⟨0, noneOffset, i+1, r x⟩
  | .imm x k => more (upd r x k) b
  | .load x y =>
    if r y + 8 ≤ xs.length then
      more (upd r x (le ((xs.drop (r y)).take 8))) b
    else ⟨36,16+8*i,i+1,0⟩
  | .eq x y z => more r (upd b x (r y == r z))
  | .select x y z => more (upd r x (if b z then r y else r x)) b
  | .sub x y z =>
    if r y < r z then ⟨33,16+8*i,i+1,0⟩
    else more (upd r x (r y - r z)) b
  | .band x y z => more (upd r x (r y &&& r z)) b

def run (bin xs : Bytes) (fuel : Nat) : Option Result := do
  let (len, prog) ← decode bin
  if xs.length ≠ len then return ⟨12,10,0,0⟩
  if fuel > 1048576 then return ⟨13,noneOffset,0,0⟩
  return exec xs prog fuel 0 (fun _ => 0) (fun _ => false)

def expected (xs : Bytes) (fuel : Nat) : Result :=
  if xs.length ≠ 8 then ⟨12,10,0,0⟩
  else if fuel > 1048576 then ⟨13,noneOffset,0,0⟩
  else if fuel < 7 then ⟨32,16+8*fuel,fuel,0⟩
  else ⟨0,noneOffset,7,le xs &&& (le xs - 1)⟩

theorem atFuel (xs : Bytes) (h : xs.length = 8) (n : Nat) :
    exec xs code n 0 (fun _ => 0) (fun _ => false) =
      if n < 7 then ⟨32,16+8*n,n,0⟩
      else ⟨0,noneOffset,7,le xs &&& (le xs - 1)⟩ := by
  have whole : xs.take 8 = xs := List.take_of_length_le (by omega)
  have enough : (if le xs = 0 then 0 else 1) ≤ le xs := by split <;> omega
  have safe := Nat.not_lt_of_ge enough
  have agree : le xs - (if le xs = 0 then 0 else 1) = le xs - 1 := by
    split <;> omega
  match n with
  | 0 | 1 | 2 | 3 | 4 | 5 | 6 | n+7 =>
    simp [code, exec, upd, h, whole, safe, enough, agree, Nat.not_lt_of_ge (Nat.le_add_left 7 _)]

theorem rawContract (input : Bytes) (budget : Nat) :
    run image input budget = some (expected input budget) := by
  simp [run, decoded, expected]
  by_cases h : input.length = 8
  · simp [h, atFuel input h]
    split <;> simp_all
  · simp [h]

theorem wire (input : Bytes) (budget : Nat) :
    (run image input budget).map Result.bytes = some (expected input budget).bytes := by
  rw [rawContract]; rfl

#print axioms decoded
#print axioms rawContract
#print axioms wire

def lower (m i : Nat) : Prop := ∃ j, j < i ∧ m.testBit j = true

theorem lower_succ (m i : Nat) :
    lower m (i+1) ↔ m%2 = 1 ∨ lower (m/2) i := by
  constructor
  · rintro ⟨_|j,h,b⟩
    · exact Or.inl (by simpa using b)
    · exact Or.inr ⟨j, by omega, by rwa [Nat.testBit_succ] at b⟩
  · rintro (one|⟨j,h,b⟩)
    · exact ⟨0,by omega,by simp [one]⟩
    · exact ⟨j+1,by omega,by rwa [Nat.testBit_succ]⟩

-- At every position it keeps a set bit exactly if some lower bit is set.
theorem lowest (m i : Nat) :
    (m &&& (m-1)).testBit i = true ↔ m.testBit i = true ∧ lower m i := by
  induction i generalizing m with
  | zero =>
    simp [Nat.testBit_and,lower]
    omega
  | succ i ih =>
    rw [Nat.testBit_and, Nat.testBit_succ, Nat.testBit_succ, lower_succ]
    by_cases odd : m%2 = 1
    · have d : (m-1)/2 = m/2 := by omega
      simp [d,odd]
    · have d : (m-1)/2 = m/2 - 1 := by omega
      rw [d, ←Nat.testBit_and, ih]
      simp [odd]

theorem exactValue (xs : Bytes) (h : xs.length = 8) (b : Nat)
    (p : 7 ≤ b) (q : b ≤ 1048576) :
    let v := le xs &&& (le xs - 1)
    v < 2^64 ∧ (run image xs b).map Result.bytes =
      some (put 4 0 ++ put 4 4294967295 ++ put 4 7 ++ put 4 0 ++
            put 8 v ++ List.replicate 264 0) := by
  have lim := le_lt xs
  rw [h] at lim
  constructor
  · exact Nat.lt_of_le_of_lt Nat.and_le_left lim
  · rw [wire]
    simp only [expected,h, ne_eq, not_true_eq_false, if_false, Nat.not_lt_of_ge p,
               gt_iff_lt, Nat.not_lt_of_ge q,Result.bytes,noneOffset]

#print axioms lowest
#print axioms exactValue

end Emperor.Reserve
