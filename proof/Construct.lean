import Std

/- B6. Fixed straight-line images over unsigned words. No claim about
   preflight, short fuel, native execution, identity of a caller or I/O. -/
namespace Emperor.Construct

abbrev B := 2^32
abbrev M := 2^64

theorem split (k : Nat) (hk : k < M) :
    (k % B) * B < M ∧ (k / B) * B < M ∧
    k % B + (k / B) * B = k := by
  unfold B M at *
  refine ⟨?_, ?_, ?_⟩ <;> omega

theorem orZero (a b : Nat) : a ||| b = 0 ↔ a = 0 ∧ b = 0 := by
  constructor
  · intro h
    have hb (i : Nat) : a.testBit i = false ∧ b.testBit i = false := by
      have := congrArg (fun n => Nat.testBit n i) h
      simpa [Nat.testBit_or] using this
    exact ⟨Nat.eq_of_testBit_eq (fun i => by simpa using (hb i).1),
           Nat.eq_of_testBit_eq (fun i => by simpa using (hb i).2)⟩
  · rintro ⟨rfl, rfl⟩
    rfl

theorem xorZero (a b : Nat) : a ^^^ b = 0 ↔ a = b := by
  constructor
  · intro h
    have := congrArg (fun v => v ^^^ b) h
    simpa [Nat.xor_assoc, Nat.xor_self] using this
  · rintro rfl
    exact Nat.xor_self _

theorem high (k : Nat) : k ^^^ (k % B) = k / B * B := by
  have p := Nat.mod_add_div (k ^^^ (k % B)) B
  unfold B at *
  rw [Nat.xor_mod_two_pow, Nat.xor_div_two_pow, Nat.mod_mod,
      Nat.div_eq_of_lt (Nat.mod_lt k (by decide : 0 < 2^32)),
      Nat.xor_self, Nat.xor_zero] at p
  omega

theorem packing (n op : Nat) (h : op < B) :
    ((n * B) ||| op) = n * B + op ∧ (op ^^^ (n * B)) = n * B + op := by
  have p := Nat.mod_add_div (n * B ||| op) B
  have q := Nat.mod_add_div (op ^^^ (n * B)) B
  have hd : op / B = 0 := Nat.div_eq_of_lt h
  have hm : op % B = op := Nat.mod_eq_of_lt h
  unfold B at *
  rw [Nat.or_mod_two_pow, Nat.or_div_two_pow, hd, hm,
      Nat.mul_mod_left, Nat.mul_div_cancel _ (by decide : 0 < 2^32),
      Nat.zero_or, Nat.or_zero] at p
  rw [Nat.xor_mod_two_pow, Nat.xor_div_two_pow, hd, hm,
      Nat.mul_mod_left, Nat.mul_div_cancel _ (by decide : 0 < 2^32),
      Nat.xor_zero, Nat.zero_xor] at q
  constructor <;> omega

structure Image where
  a : Nat
  b : Nat
  c : Nat
  d : Nat
  e : Nat
  f : Nat
  g : Nat
deriving DecidableEq

def gold (k : Nat) : Image :=
  ⟨0x11a5243a7, 0x80005, 0x105, k % B * B + 0x201,
    k / B * B + 0x20203, 0x2010110, 0x100⟩

theorem injective (k l : Nat) (h : gold k = gold l) : k = l := by
  simp only [gold, Image.mk.injEq] at h
  unfold B at h
  omega

def residual (c : Image) (k : Nat) :=
  (c.a ^^^ 0x11a5243a7) ||| (c.b ^^^ 0x80005) ||| (c.c ^^^ 0x105) |||
  (c.f ^^^ 0x2010110) ||| (c.g ^^^ 0x100) |||
  ((c.e ^^^ 0x20203) ^^^ (k ^^^ (k % B))) |||
  ((c.d ^^^ 0x201) ^^^ (k % B * B))

theorem residualZero (c : Image) (k : Nat) : residual c k = 0 ↔ c = gold k := by
  cases c
  simp only [residual, orZero, Nat.xor_assoc, high, xorZero,
      (packing (k / B) 0x20203 (by decide)).2,
      (packing (k % B) 0x201 (by decide)).2, gold, Image.mk.injEq]
  simp only [and_assoc, and_left_comm, and_comm]

/- A word carries one 8-byte little-endian cell. These are the complete images.
   The first two words specify format, profile, cell count, L and O. -/
def maker : List Nat := [
  0x1011a5243a7, 0x380008001f,
  0x1a5243a700000101, 0x100010103, 0x145, 0x800000201,
  0x8000500000101, 0x20145, 0x1000000201, 0x10500000101,
  0x20145, 0x105, 0x100000303, 0x3010414, 0x3010513,
  0x3040412, 0x3050512, 0x20100000101, 0x1040416,
  0x1800000201, 0x20445, 0x2020300000101, 0x1050516,
  0x2000000201, 0x20545, 0x201011000000101, 0x2800000201,
  0x20145, 0x10000000101, 0x3000000201, 0x20145, 0x3800000201, 0x200]

def checker : List Nat := [
  0x11a5243a7, 0x40002d,
  0x305, 0x1a5243a700000401, 0x100040403, 0x4030117, 0x800000201,
  0x20305, 0x8000500000401, 0x4030317, 0x3010116, 0x1000000201,
  0x20305, 0x10500000401, 0x4030317, 0x3010116, 0x2800000201,
  0x20305, 0x201011000000401, 0x4030317, 0x3010116, 0x3000000201,
  0x20305, 0x10000000401, 0x4030317, 0x3010116, 0x3800000201,
  0x20505, 0x50603, 0x6050517, 0x2000000201, 0x2060618,
  0x20305, 0x2020300000401, 0x4030317, 0x5030317, 0x3010116,
  0x1800000201, 0x20305, 0x20100000401, 0x4030317, 0x6030317,
  0x3010116, 0x10020, 0x100000701, 0x70022, 0x0]

def Image.words (c : Image) := [c.a,c.b,c.c,c.d,c.e,c.f,c.g]
def Image.stores (c : Image) :=
  [(0,c.a),(8,c.b),(16,c.c),(24,c.d),(32,c.e),(40,c.f),(48,c.g)]

structure Machine where
  r : Nat → Nat
  b : Nat → Bool
  out : List (Nat × Nat)

def initial : Machine := ⟨fun _ => 0, fun _ => false, []⟩

def Machine.put (s : Machine) (x v : Nat) : Machine :=
  {s with r := fun j => if j == x then v else s.r j}

inductive Result where
  | ok (value : Nat) (writes : List (Nat × Nat))
  | overflow
  | other
deriving DecidableEq, Repr

/- Only aligned input words and EMIT64 writes in the 56-byte window.
   This interpreter models the operations in three prevalidated programs.
   Unused fields, profiles, unaligned accesses, fuel and precise error
   locations are outside its domain. -/
inductive Op where
  | ret | constant | high | get | add | mul | div | mod | or | xor | shl | eq | sel | out | other
deriving DecidableEq

def opcode : Nat → Op
  | 0 => .ret
  | 1 => .constant
  | 3 => .high
  | 5 => .get
  | 16 => .add
  | 18 => .mul
  | 19 => .div
  | 20 => .mod
  | 22 => .or
  | 23 => .xor
  | 24 => .shl
  | 32 => .eq
  | 34 => .sel
  | 69 => .out
  | _ => .other

structure Cell where
  op : Op
  x : Nat
  y : Nat
  z : Nat
  k : Nat
deriving DecidableEq

def decode (h : Nat) : Cell :=
  ⟨opcode (h % 256), h / 256 % 256, h / 65536 % 256, h / 16777216 % 256, h / B⟩

def makerCells : List Cell := [
  ⟨.constant,1,0,0,441598887⟩, ⟨.high,1,1,0,1⟩, ⟨.out,1,0,0,0⟩, ⟨.constant,2,0,0,8⟩,
  ⟨.constant,1,0,0,524293⟩, ⟨.out,1,2,0,0⟩, ⟨.constant,2,0,0,16⟩, ⟨.constant,1,0,0,261⟩,
  ⟨.out,1,2,0,0⟩, ⟨.get,1,0,0,0⟩, ⟨.high,3,0,0,1⟩, ⟨.mod,4,1,3,0⟩,
  ⟨.div,5,1,3,0⟩, ⟨.mul,4,4,3,0⟩, ⟨.mul,5,5,3,0⟩, ⟨.constant,1,0,0,513⟩,
  ⟨.or,4,4,1,0⟩, ⟨.constant,2,0,0,24⟩, ⟨.out,4,2,0,0⟩, ⟨.constant,1,0,0,131587⟩,
  ⟨.or,5,5,1,0⟩, ⟨.constant,2,0,0,32⟩, ⟨.out,5,2,0,0⟩, ⟨.constant,1,0,0,33620240⟩,
  ⟨.constant,2,0,0,40⟩, ⟨.out,1,2,0,0⟩, ⟨.constant,1,0,0,256⟩, ⟨.constant,2,0,0,48⟩,
  ⟨.out,1,2,0,0⟩, ⟨.constant,2,0,0,56⟩, ⟨.ret,2,0,0,0⟩]

theorem makerDecoded : (maker.drop 2).map decode = makerCells := by decide

def checkerCells : List Cell := [
  ⟨.get,3,0,0,0⟩, ⟨.constant,4,0,0,441598887⟩, ⟨.high,4,4,0,1⟩, ⟨.xor,1,3,4,0⟩,
  ⟨.constant,2,0,0,8⟩, ⟨.get,3,2,0,0⟩, ⟨.constant,4,0,0,524293⟩, ⟨.xor,3,3,4,0⟩,
  ⟨.or,1,1,3,0⟩, ⟨.constant,2,0,0,16⟩, ⟨.get,3,2,0,0⟩, ⟨.constant,4,0,0,261⟩,
  ⟨.xor,3,3,4,0⟩, ⟨.or,1,1,3,0⟩, ⟨.constant,2,0,0,40⟩, ⟨.get,3,2,0,0⟩,
  ⟨.constant,4,0,0,33620240⟩, ⟨.xor,3,3,4,0⟩, ⟨.or,1,1,3,0⟩, ⟨.constant,2,0,0,48⟩,
  ⟨.get,3,2,0,0⟩, ⟨.constant,4,0,0,256⟩, ⟨.xor,3,3,4,0⟩, ⟨.or,1,1,3,0⟩,
  ⟨.constant,2,0,0,56⟩, ⟨.get,5,2,0,0⟩, ⟨.high,6,5,0,0⟩, ⟨.xor,5,5,6,0⟩,
  ⟨.constant,2,0,0,32⟩, ⟨.shl,6,6,2,0⟩, ⟨.get,3,2,0,0⟩, ⟨.constant,4,0,0,131587⟩,
  ⟨.xor,3,3,4,0⟩, ⟨.xor,3,3,5,0⟩, ⟨.or,1,1,3,0⟩, ⟨.constant,2,0,0,24⟩,
  ⟨.get,3,2,0,0⟩, ⟨.constant,4,0,0,513⟩, ⟨.xor,3,3,4,0⟩, ⟨.xor,3,3,6,0⟩,
  ⟨.or,1,1,3,0⟩, ⟨.eq,0,1,0,0⟩, ⟨.constant,7,0,0,1⟩, ⟨.sel,0,7,0,0⟩,
  ⟨.ret,0,0,0,0⟩]

theorem checkerDecoded : (checker.drop 2).map decode = checkerCells := by decide

def exec (input : Nat → Option Nat) : List Cell → Machine → Result
| [], _ => .other
| h :: tail, s =>
  let x := h.x
  let y := h.y
  let z := h.z
  let k := h.k
  let v := s.r y
  let w := s.r z
  match h.op with
  | .ret => if tail.isEmpty then .ok (s.r x) s.out.reverse else .other
  | .constant => exec input tail (s.put x k)
  | .high => exec input tail (s.put x (v % B + k * B))
  | .get => match input v with
            | none => .other
            | some u => exec input tail (s.put x u)
  | .add => if v+w < M then exec input tail (s.put x (v+w)) else .overflow
  | .mul => if decide (v*w < M) then exec input tail (s.put x (v*w)) else .overflow
  | .div => if w == 0 then .other else exec input tail (s.put x (v / w))
  | .mod => if w == 0 then .other else exec input tail (s.put x (v % w))
  | .or => exec input tail (s.put x (v ||| w))
  | .xor => exec input tail (s.put x (v ^^^ w))
  | .shl => if w ≥ 64 then .other else
            if decide (v * 2^w < M) then exec input tail (s.put x (v * 2^w)) else .overflow
  | .eq => exec input tail {s with b := fun j => if j == x then v == w else s.b j}
  | .sel => exec input tail (s.put x (if s.b z then v else s.r x))
  | .out => if v % 8 == 0 && v ≤ 48 then
              exec input tail {s with out := (v,s.r x)::s.out}
            else .other
  | _ => .other

set_option maxHeartbeats 3000000
set_option maxRecDepth 4096

def arg (k : Nat) : Nat → Option Nat :=
  fun j => if j == 0 then some k else none

def query (c : Image) (k : Nat) : Nat → Option Nat :=
  fun j => if j == 0 then some c.a else if j == 8 then some c.b else
    if j == 16 then some c.c else if j == 24 then some c.d else
    if j == 32 then some c.e else if j == 40 then some c.f else
    if j == 48 then some c.g else if j == 56 then some k else none

def run (file : List Nat) (input : Nat → Option Nat) := exec input ((file.drop 2).map decode) initial

theorem emitted (k : Nat) (hk : k < M) :
    run maker (arg k) = .ok 56 (gold k).stores := by
  rw [run, makerDecoded]
  simp [exec, Machine.put, initial, makerCells, arg, B, M]
  change (if k % B * B < M then
            if k / B * B < M then
              Result.ok 56 [(0,0x11a5243a7),(8,0x80005),(16,0x105),
                (24,(k % B * B) ||| 0x201),(32,(k / B * B) ||| 0x20203),
                (40,0x2010110),(48,0x100)]
            else Result.overflow
          else Result.overflow) = _
  rw [if_pos (split k hk).1, if_pos (split k hk).2.1,
      (packing (k % B) 0x201 (by decide)).1, (packing (k / B) 0x20203 (by decide)).1]
  rfl

theorem checked (c : Image) (k : Nat) (hk : k < M) :
    run checker (query c k) = .ok (if c = gold k then 1 else 0) [] := by
  rw [run, checkerDecoded]
  simp [exec, Machine.put, initial, checkerCells, query, B, M]
  change (if k % B * B < M then
            Result.ok (if residual c k = 0 then 1 else 0) []
          else Result.overflow) = _
  rw [if_pos (split k hk).1]
  simp only [beq_iff_eq, residualZero]

theorem accepted (c : Image) (k : Nat) (hk : k < M) :
    run checker (query c k) = .ok 1 [] ↔ c = gold k := by
  rw [checked c k hk]
  by_cases h : c = gold k <;> simp [h]

theorem uniqueConstant (c : Image) (k l : Nat) (hk : k < M) (hl : l < M)
    (a : run checker (query c k) = .ok 1 [])
    (b : run checker (query c l) = .ok 1 []) : k = l := by
  exact injective k l (((accepted c k hk).mp a).symm.trans ((accepted c l hl).mp b))

def addition (k : Nat) : List Cell :=
  [⟨.get,1,0,0,0⟩, ⟨.constant,2,0,0,k%B⟩, ⟨.high,2,2,0,k/B⟩,
   ⟨.add,1,1,2,0⟩, ⟨.ret,1,0,0,0⟩]

theorem productDecoded (k : Nat) :
    ((gold k).words.drop 2).map decode = addition k := by
  have lo : ∀ n, decode (n * B + 0x201) = ⟨.constant,2,0,0,n⟩ := by
    intro n
    unfold decode B
    rw [show (n * 2^32 + 0x201) % 256 = 1 by omega]
    simp only [show opcode 1 = .constant from rfl, Cell.mk.injEq]
    repeat' first | constructor | omega
  have hi : ∀ n, decode (n * B + 0x20203) = ⟨.high,2,2,0,n⟩ := by
    intro n
    unfold decode B
    rw [show (n * 2^32 + 0x20203) % 256 = 3 by omega]
    simp only [show opcode 3 = .high from rfl, Cell.mk.injEq]
    repeat' first | constructor | omega
  change [decode 0x105, decode (k%B * B + 0x201), decode (k/B * B + 0x20203),
           decode 0x2010110, decode 0x100] = _
  rw [lo, hi]
  rfl

theorem added (k x : Nat) :
    run (gold k).words (arg x) = if x+k < M then .ok (x+k) [] else .overflow := by
  rw [run, productDecoded]
  simp [exec, addition, Machine.put, initial, arg]
  rw [show k%B + k/B*B = k by unfold B; omega]

theorem chain (c : Image) (k : Nat) (x : Fin M) (hk : k < M)
    (yes : run checker (query c k) = .ok 1 []) :
    run maker (arg k) = .ok 56 c.stores ∧
    run c.words (arg x.val) = if x.val+k < M then .ok (x.val+k) [] else .overflow := by
  rw [(accepted c k hk).mp yes]
  exact ⟨emitted k hk, added k x.val⟩

/- Word encoding. The short little-endian recursion is the one used for
   Reserve. Keep this file importable with Std alone for isolated replay. -/
abbrev Bytes := List UInt8

def put : Nat → Nat → Bytes
| 0, _ => []
| n+1, v => v.toUInt8 :: put n (v/256)

def readLE : Bytes → Nat
| [] => 0
| b :: bs => b.toNat + 256 * readLE bs

theorem roundTrip (n v : Nat) (h : v < 256^n) : readLE (put n v) = v := by
  induction n generalizing v with
  | zero => simp [put, readLE] at *; omega
  | succ n ih =>
    rw [Nat.pow_succ] at h
    rw [put, readLE, ih _ (by omega)]
    exact Nat.mod_add_div v _

def wire (ws : List Nat) := ws.flatMap (put 8)

def readWords : Nat → Bytes → List Nat
| 0, _ => []
| n+1, v => readLE (v.take 8) :: readWords n (v.drop 8)

theorem bytesRoundTrip (ws : List Nat) (h : ∀ w ∈ ws, w < M) :
    readWords ws.length (wire ws) = ws ∧ (wire ws).length = 8 * ws.length := by
  induction ws with
  | nil => exact ⟨rfl, rfl⟩
  | cons x xs ih =>
    simp only [List.forall_mem_cons] at h
    obtain ⟨l, r⟩ := ih h.2
    have len : (put 8 x).length = 8 := rfl
    have take : ∀ ys, ((put 8 x) ++ ys).take 8 = put 8 x := by
      intro ys
      exact @List.take_left UInt8 (put 8 x) ys
    have drop : ∀ ys, ((put 8 x) ++ ys).drop 8 = ys := by
      intro ys
      exact @List.drop_left UInt8 (put 8 x) ys
    have one : readLE (put 8 x) = x := roundTrip 8 x h.1
    change readWords (xs.length+1) (put 8 x ++ wire xs) = _ ∧
           (put 8 x ++ wire xs).length = _
    rw [readWords, take, drop, one, l, List.length_append, len, r, List.length_cons]
    exact ⟨rfl, by omega⟩

theorem outputBound (k : Nat) (hk : k < M) : ∀ v ∈ (gold k).words, v < M := by
  simp [gold, Image.words, M, B] at *
  repeat' apply And.intro
  all_goals omega

theorem productWire (k : Nat) (hk : k < M) :
    readWords 7 (wire (gold k).words) = (gold k).words ∧
    (wire (gold k).words).length = 56 :=
  bytesRoundTrip (gold k).words (outputBound k hk)

theorem fixedBounds : (∀ w ∈ maker, w < M) ∧ (∀ w ∈ checker, w < M) := by decide

theorem fixedWire :
    readWords 33 (wire maker) = maker ∧ (wire maker).length = 264 ∧
    readWords 47 (wire checker) = checker ∧ (wire checker).length = 376 := by
  have hm := bytesRoundTrip maker fixedBounds.1
  exact ⟨hm.1, hm.2, bytesRoundTrip checker fixedBounds.2⟩

#print axioms makerDecoded
#print axioms checkerDecoded
#print axioms emitted
#print axioms checked
#print axioms uniqueConstant
#print axioms productDecoded
#print axioms chain
#print axioms productWire
#print axioms fixedWire
end Emperor.Construct
