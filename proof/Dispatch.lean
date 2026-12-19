import Std

/- A small semantics for the dispatch region of the two linked engines.
   PC is an offset from the first byte of .text. Opcode fetch, the entry
   invariant and the behavior at each destination are separate obligations. -/
namespace Emperor.Dispatch

structure Code where
  stop : Nat
  first : Nat
  ext : Nat
  second : Nat
  dest : List Nat

-- Addresses are relative to the same code base. A negative target fails.
def jump (pc field modulus : Nat) : Option Nat :=
  if 2 * field < modulus then some (pc + field)
  else if modulus ≤ pc + field then some (pc + field - modulus)
  else none

-- Conditions after a comparison of the byte in r11d with an immediate.
def takeBranch (cc x y : Nat) : Option Bool :=
  match cc with
  | 2 => some (decide (x < y))
  | 3 => some (decide (x ≥ y))
  | 4 => some (x == y)
  | 6 => some (decide (x ≤ y))
  | 7 => some (decide (x > y))
  | _ => none

def branch (pc bytes left x y : Nat) : Option Nat := do
  let short := bytes % 256 / 16 == 7
  let near := bytes % 256 == 15 && bytes / 256 % 256 / 16 == 8
  if !short && !near then none else
  let size := if short then 2 else 6
  if left < size then none else
  let cc := (if short then bytes else bytes / 256) % 16
  let take ← takeBranch cc x y
  if !take then return pc + size
  if short then jump (pc+2) (bytes / 256 % 256) 256
  else jump (pc+6) (bytes / 65536 % 4294967296) 4294967296

-- Consume either one JMP or a CMP/TEST immediately followed by a Jcc.
-- 41 83 fb ib is CMP r11d, sign-extended imm8. Reject negative immediates.
-- 45 85 db is TEST r11d, r11d, equivalent for these conditions to CMP with 0.
def step (pc bytes left x : Nat) : Option Nat :=
  if bytes % 256 == 0xeb && left ≥ 2 then
    jump (pc+2) (bytes / 256 % 256) 256
  else if bytes % 256 == 0xe9 && left ≥ 5 then
    jump (pc+5) (bytes / 256 % 4294967296) 4294967296
  else if bytes % 16777216 == 0xdb8545 && left ≥ 3 then
    branch (pc+3) (bytes / 16777216) (left-3) x 0
  else if bytes % 16777216 == 0xfb8341 && left ≥ 4 then
    let imm := bytes / 16777216 % 256
    if imm < 128 then branch (pc+4) (bytes / 4294967296) (left-4) x imm
    else none
  else none

def window (c : Code) (pc : Nat) : Option (Nat × Nat) :=
  if 651 ≤ pc ∧ pc < c.stop then some (c.first >>> (8*(pc-651)), c.stop-pc)
  else if c.ext ≤ pc ∧ pc < c.ext+53 then some (c.second >>> (8*(pc-c.ext)), c.ext+53-pc)
  else none

def run (c : Code) (x : Nat) : Nat → Nat → Option Nat
  | 0, _ => none
  | n+1, pc =>
    match window c pc with
    | none => some pc
    | some (bytes, left) =>
      match step pc bytes left x with
      | none => none
      | some next => run c x n next

-- Slots in dest. The last slot is the internal failure handler.
def slot (x : Nat) : Nat :=
  if x < 6 then x
  else if 16 ≤ x ∧ x < 26 then x - 10
  else if 32 ≤ x ∧ x < 36 then x - 16
  else if 48 ≤ x ∧ x < 52 then x - 28
  else if 64 ≤ x ∧ x < 70 then 24
  else 25

def correct (c : Code) (x : Nat) : Bool :=
  match c.dest[slot x]? with
  | none => false
  | some pc => run c x 29 651 == some pc

-- Each little-endian integer spans the entire indicated window, including
-- any zero high bytes. The second window begins at the extended dispatcher.
def compact : Code :=
  ⟨855, 0x45ce900000124840f23fb83410000011d840f22fb834100000115840f21fb83410000010d840f20fb834100000108840f19fb8341000000f1840f18fb8341000000f6840f17fb8341000000fb840f16fb8341000000fd840f15fb8341000000f1840f14fb8341000000e8840f13fb8341000000e4840f12fb8341000000e0840f11fb8341000000dc840f10fb8341000000c2840f05fb8341000000b6840f04fb8341000000ae840f03fb8341000001df840f02fb8341000000b9840f01fb8341000001ff840fdb8545,
   1971, 0xa7e9fffffcdd870f45fb8341fffffce7820f40fb8341537433fb83410000008b840f32fb83413c7431fb83412f7430fb8341,
   [1171, 855, 1159, 864, 882, 904, 940, 954, 968, 982, 1001, 1023, 1031, 1036, 1041, 1074, 1089, 1107, 1125, 1142, 2024, 2043, 2132, 2082, 2191, 1216]⟩

def tree : Code :=
  ⟨956, 0x169e90000053d860f45fb834100000178e9000004df840f33fb83410000051b840f32fb8341000004cc840f31fb8341000004c3840f30fb8341000001a5e900000160840f23fb834100000159840f22fb834100000151840f21fb834100000149840f20fb83412deb5c7340fb8341087230fb8341000001e0e900000157840f19fb834100000140840f18fb834100000145840f17fb83410000014a840f16fb83410000014c840f15fb834100000140840f14fb834100000137840f13fb834100000133840f12fb83410000012f840f11fb83410000012b840f10fb834100000249e900000116840f05fb83410000010a840f04fb834100000102840f03fb834100000233840f02fb83410000010d840f01fb834100000253840f00fb8341417310fb8341000000b0830f20fb8341,
   2072, 0xa7e9fffffcdd870f45fb8341fffffce7820f40fb8341537433fb83410000008b840f32fb83413c7431fb83412f7430fb8341,
   [1272, 956, 1260, 965, 983, 1005, 1041, 1055, 1069, 1083, 1102, 1124, 1132, 1137, 1142, 1175, 1190, 1208, 1226, 1243, 2125, 2144, 2233, 2183, 2292, 1317]⟩

private theorem checked (c : Code)
    (h : (List.range 256).all (correct c) = true) (x : Nat) (hx : x < 256) :
    ∃ pc, c.dest[slot x]? = some pc ∧ run c x 29 651 = some pc := by
  have yes := List.all_eq_true.mp h x (List.mem_range.mpr hx)
  unfold correct at yes
  split at yes
  · contradiction
  · exact ⟨_, by assumption, eq_of_beq yes⟩

set_option maxRecDepth 16000
set_option maxHeartbeats 8000000

theorem compact_dispatch (x : Nat) (hx : x < 256) :
    ∃ pc, compact.dest[slot x]? = some pc ∧ run compact x 29 651 = some pc :=
  checked compact (by decide +kernel) x hx

theorem tree_dispatch (x : Nat) (hx : x < 256) :
    ∃ pc, tree.dest[slot x]? = some pc ∧ run tree x 29 651 = some pc :=
  checked tree (by decide +kernel) x hx

#print axioms compact_dispatch
#print axioms tree_dispatch

end Emperor.Dispatch
