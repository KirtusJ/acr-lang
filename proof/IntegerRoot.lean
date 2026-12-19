import Std

namespace Emperor.IntegerRoot

/-- Specialized loop of the isqrt64 example after decoding.
    r and b are registers 1 and 2. The input x stays in register 0. -/
def loop (x : Nat) : Nat → Nat → Nat → Option Nat
  | 0, r, _ => some r
  | n+1, r, b =>
    let c := r ||| b
    let sq := c*c
    if sq < 2^64 then
      loop x n (if x < sq then r else c) (b >>> 1)
    else none

def Good (x n r : Nat) : Prop :=
  2^n ∣ r ∧ r + 2^n ≤ 2^32 ∧ r*r ≤ x ∧ x < (r+2^n)*(r+2^n)

theorem setBit (r n : Nat) (h : 2^(n+1) ∣ r) :
    r ||| 2^n = r + 2^n := by
  obtain ⟨a,ha⟩ := h
  rw [ha, ← Nat.two_pow_add_eq_or_of_lt
    (i := n+1) (by rw [Nat.pow_succ]; have := Nat.two_pow_pos n; omega : 2^n < 2^(n+1)) a]

theorem refineStep (x n r : Nat) (h : Good x (n+1) r) :
    let c := r ||| 2^n
    c*c < 2^64 ∧ Good x n (if x < c*c then r else c) := by
  dsimp only
  obtain ⟨d,hi,lo,up⟩ := h
  rw [setBit _ _ d]
  have p : 0 < 2^n := Nat.two_pow_pos n
  have e : 2^(n+1) = 2^n + 2^n := by rw [Nat.pow_succ]; omega
  have lt : r+2^n < 2^32 := by omega
  have dr : 2^n ∣ r := Nat.dvd_trans (Nat.pow_dvd_pow 2 (Nat.le_succ n)) d
  have dc := Nat.dvd_add dr (Nat.dvd_refl (2^n))
  have square : (r+2^n)*(r+2^n) < 2^32*2^32 :=
    Nat.mul_lt_mul_of_lt_of_lt lt lt
  refine ⟨square,?_⟩
  have bound : r+2^n+2^n = r+2^(n+1) := by omega
  split
  · exact ⟨dr, Nat.le_of_lt lt, lo, by assumption⟩
  · exact ⟨dc, bound ▸ hi, by omega, by rw [bound]; exact up⟩

theorem solve (x n r b : Nat) (h : Good x n r) (bit : n ≠ 0 → b*2 = 2^n) :
    ∃ y, loop x n r b = some y ∧ y*y ≤ x ∧ x < (y+1)*(y+1) := by
  induction n generalizing r b with
  | zero => exact ⟨r,rfl,h.2.2⟩
  | succ n ih =>
    have eq : b = 2^n := by
      have hx := bit (Nat.succ_ne_zero n)
      rw [Nat.pow_succ] at hx
      omega
    subst b
    obtain ⟨safe,next⟩ := refineStep _ _ _ h
    rw [loop,if_pos safe]
    apply ih _ _ next
    intro nz
    rw [Nat.shiftRight_eq_div_pow]
    cases n with
    | zero => contradiction
    | succ k => rw [Nat.pow_succ]; simp

theorem isqrt64 (x : Nat) (hx : x < 2^64) :
    ∃ y, loop x 32 0 (2^31) = some y ∧ y*y ≤ x ∧ x < (y+1)*(y+1) :=
  solve x 32 0 (2^31) ⟨Nat.dvd_zero _, Nat.le_refl _, Nat.zero_le _, hx⟩ (fun _ => rfl)

#print axioms setBit
#print axioms refineStep
#print axioms solve
#print axioms isqrt64

/- Only the opcodes, nonnegative word inputs and fixed structured control
   of this one image. The general validator and machine dispatch are external. -/
structure Reg where
  r : Nat → Nat
  b : Nat → Bool

def set (s : Reg) (i v : Nat) : Reg :=
  {s with r := fun j => if j == i then v else s.r j}

def flag (s : Reg) (i : Nat) (v : Bool) : Reg :=
  {s with b := fun j => if j == i then v else s.b j}

structure Cell where
  op : Nat
  x : Nat
  y : Nat
  z : Nat
  k : Nat

def act (input : Nat) (s : Reg) (c : Cell) : Option Reg :=
  match c.op with
  | 1 => some (set s c.x c.k)
  | 2 => some (set s c.x (s.r c.y))
  | 5 => if s.r c.y = 0 then some (set s c.x input) else none
  | 18 =>
    let v := s.r c.y * s.r c.z
    if v < 2^64 then some (set s c.x v) else none
  | 22 => some (set s c.x (s.r c.y ||| s.r c.z))
  | 25 => if s.r c.z < 64 then some (set s c.x (s.r c.y >>> s.r c.z)) else none
  | 33 => some (flag s c.x (decide (s.r c.y < s.r c.z)))
  | 34 => some (set s c.x (if s.b c.z then s.r c.y else s.r c.x))
  | _ => none

def start : List Cell :=
  [⟨1,0,0,0,0⟩, ⟨5,0,0,0,0⟩, ⟨1,3,0,0,1⟩, ⟨1,2,0,0,2147483648⟩, ⟨1,15,0,0,32⟩]

def body : List Cell :=
  [⟨22,4,1,2,0⟩, ⟨18,5,4,4,0⟩, ⟨33,0,0,5,0⟩, ⟨34,4,1,0,0⟩,
   ⟨2,1,4,0,0⟩, ⟨25,2,2,3,0⟩]

def execute (x : Nat) : List Cell → Reg → Option Reg
  | [], s => some s
  | c::cs, s => (act x s c).bind (execute x cs)

def iterations (x : Nat) : Nat → Reg → Option Nat
  | 0, s => some (s.r 1)
  | n+1, s => (execute x body s).bind (iterations x n)

def job (x : Nat) : Option Nat :=
  (execute x start ⟨fun _ => 0, fun _ => false⟩).bind fun s =>
    if s.r 15 ≤ 32 then iterations x (s.r 15) s else none

theorem one (x : Nat) (s : Reg) (h0 : s.r 0 = x) (h3 : s.r 3 = 1) :
    let c := s.r 1 ||| s.r 2
    if c*c < 2^64 then
      ∃ t, execute x body s = some t ∧ t.r 0 = x ∧ t.r 3 = 1 ∧
        t.r 1 = (if x < c*c then s.r 1 else c) ∧ t.r 2 = s.r 2 >>> 1
    else execute x body s = none := by
  dsimp only
  split
  · rename_i safe
    have h : (s.r 1 ||| s.r 2) * (s.r 1 ||| s.r 2) < 2^64 := safe
    simp only [execute,body,act,Option.bind,set,flag,Nat.reduceBEq,Nat.reduceEqDiff,
      Bool.false_eq_true, ↓reduceIte,h,h0,h3,Nat.reduceLT,decide_eq_true_eq]
    exact ⟨_,rfl,h0,h3,rfl,rfl⟩
  · rename_i bad
    simp only [execute,body,act,Option.bind,set,Nat.reduceBEq,Nat.reduceEqDiff,
      Bool.false_eq_true, ↓reduceIte,bad]

theorem instructionLoop (x n : Nat) (s : Reg) (h0 : s.r 0 = x) (h3 : s.r 3 = 1) :
    iterations x n s = loop x n (s.r 1) (s.r 2) := by
  induction n generalizing s with
  | zero => rfl
  | succ n ih =>
    have hs := one x s h0 h3
    dsimp only at hs
    rw [iterations,loop]
    split at hs
    · rename_i safe
      obtain ⟨t,ht,a,b,c,d⟩ := hs
      rw [ht,if_pos safe]
      change iterations x n t = _
      rw [ih t a b,c,d]
    · rename_i bad
      rw [hs,if_neg bad]
      rfl

attribute [local irreducible] iterations loop

def initial (x : Nat) : Reg :=
  let s : Reg := ⟨fun _ => 0, fun _ => false⟩
  set (set (set (set (set s 0 0) 0 x) 3 1) 2 (2^31)) 15 32

def after (x : Nat) (first : Option Reg) : Option Nat :=
  first.bind fun s => if s.r 15 ≤ 32 then iterations x (s.r 15) s else none

theorem initial_step (x n r bit : Nat) (s : Reg)
    (h0 : s.r 0 = x) (h3 : s.r 3 = 1) (hk : s.r 15 = n)
    (hn : n ≤ 32) (hr : s.r 1 = r) (hb : s.r 2 = bit) :
    after x (some s) = loop x n r bit := by
  subst n r bit
  change (if s.r 15 ≤ 32 then iterations x (s.r 15) s else none) = _
  rw [if_pos hn]
  exact instructionLoop x (s.r 15) s h0 h3

theorem concrete (x : Nat) :
    job x = loop x 32 0 (2^31) := by
  have h : execute x start ⟨fun _ => 0, fun _ => false⟩ = some (initial x) := rfl
  exact Eq.trans (congrArg (after x) h)
    (initial_step x 32 0 (2^31) (initial x) rfl rfl rfl (Nat.le_refl _) rfl rfl)

theorem program (x : Nat) (hx : x < 2^64) :
    ∃ y, job x = some y ∧ y*y ≤ x ∧ x < (y+1)*(y+1) := by
  obtain ⟨y,e,h⟩ := isqrt64 x hx
  exact ⟨y,Eq.trans (concrete x) e,h⟩

#print axioms one
#print axioms instructionLoop
#print axioms program

def bytes : List Nat :=
  let cells := start ++ [⟨51,0,15,0,32⟩] ++ body ++ [⟨50,1,0,0,0⟩, ⟨0,1,0,0,0⟩]
  [167,67,82,26,1,1,0,0,14,0,8,0,0,0,0,0] ++ cells.flatMap fun c =>
    [c.op,c.x,c.y,c.z,c.k % 256,c.k / 256 % 256,c.k / 65536 % 256,c.k / 16777216 % 256]

/-- A partial decoder for this shape of program. The control cells select
    r15 with cap 32, an END for REPEAT, and a return of r1. Other control
    layouts are outside this theorem, including other legal Emperor programs. -/
def readCells : Nat → List Nat → Option (List Cell × List Nat)
  | 0, rest => some ([], rest)
  | n+1, op::i::j::z::a::b::c::d::xs => do
    let (tail, rest) ← readCells n xs
    pure (⟨op,i,j,z,a+256*b+65536*c+16777216*d⟩::tail, rest)
  | _, _ => none

def parse (raw : List Nat) : Option (List Cell × List Cell) := do
  guard (raw.take 16 == [167,67,82,26,1,1,0,0,14,0,8,0,0,0,0,0])
  let (init, tail) ← readCells 5 (raw.drop 16)
  guard (tail.take 8 == [51,0,15,0,32,0,0,0])
  let (ops, finish) ← readCells 6 (tail.drop 8)
  guard (finish == [50,1,0,0,0,0,0,0,0,1,0,0,0,0,0,0])
  pure (init, ops)

theorem layout : parse bytes = some (start,body) := by rfl

/-- Evaluate the parsed parts. Return the successful value and charge.
    No shortage diagnostics, malformed programs or ABI modeled here. -/
def rounds (x : Nat) (ops : List Cell) : Nat → Reg → Option Nat
  | 0, s => some (s.r 1)
  | n+1, s => (execute x ops s).bind (rounds x ops n)

theorem agree (x n : Nat) : rounds x body n = iterations x n := by
  induction n with
  | zero => funext s; rw [rounds,iterations]
  | succ n ih =>
    funext s
    rw [rounds,iterations,ih]

def charge (init ops : List Cell) (n : Nat) : Nat :=
  init.length + 1 + n * (ops.length + 1) + 1

def imageRun (raw : List Nat) (x : Nat) : Option (Nat × Nat) := do
  let (init, ops) ← parse raw
  let s ← execute x init ⟨fun _ => 0, fun _ => false⟩
  let n := s.r 15
  guard (n ≤ 32)
  let v ← rounds x ops n s
  pure (v, charge init ops n)

theorem parsedRun (x : Nat) (s : Reg) (n y : Nat)
    (h : execute x start ⟨fun _ => 0, fun _ => false⟩ = some s)
    (hn : s.r 15 = n) (safe : n ≤ 32)
    (result : iterations x n s = some y) :
    imageRun bytes x = some (y, charge start body n) := by
  unfold imageRun
  rw [layout]
  simp only [bind, Option.bind, h, hn, guard, safe, decide_true, ↓reduceIte, pure,
    agree, result]

theorem image (x : Nat) (hx : x < 2^64) :
    ∃ y, imageRun bytes x = some (y,231) ∧ y*y ≤ x ∧ x < (y+1)*(y+1) := by
  obtain ⟨y,e,hy⟩ := isqrt64 x hx
  refine ⟨y,?_,hy⟩
  exact parsedRun x (initial x) 32 y rfl rfl (Nat.le_refl _)
    (Eq.trans (instructionLoop x 32 (initial x) rfl rfl) e)

#print axioms layout
#print axioms image

end Emperor.IntegerRoot

def main (args : List String) : IO Unit := do
  let [path] := args | throw (IO.userError "expected an image")
  let data ← IO.FS.readBinFile path
  unless data.size == 128 && data.data.toList.map UInt8.toNat == Emperor.IntegerRoot.bytes do
    throw (IO.userError "integer root bytes differ")
  IO.println "128 bytes match"
