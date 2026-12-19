import Std

/- Arithmetic behind the compact validator. The table itself is compared with
   the flat build in tests/validators.py. No theorem about an instruction
   decoder, the dispatch path or x86 atomicity follows from these identities. -/
namespace Emperor.Predicates

abbrev Byte := BitVec 8

def allowed (limit : Byte) : Prop :=
  limit = 1 ∨ limit = 2 ∨ limit = 8 ∨ limit = 16

def mask (limit : Byte) := ~~~ (limit - 1)

theorem field (x limit : Byte) (ok : allowed limit) :
    x &&& mask limit = 0 ↔ x < limit := by
  unfold allowed at ok
  unfold mask
  bv_decide

theorem flag (op : Byte) (h : op ≤ 0x45) :
    op &&& 0x80 = 0 := by bv_decide

-- The sentinel -1 cannot be a valid descriptor. Its low byte would be 255.
theorem reserved (x y z imm : Byte) (h : imm = 0 ∨ imm = 128) :
    (mask z ++ mask y ++ mask x ++ imm) ≠ (0xffffffff : BitVec 32) := by
  bv_decide

-- Presence of an earlier field failure sees no cancellation in the word.
theorem packed (op x y z a b c i : Byte) (h : op ≤ 0x45) (hi : i = 0 ∨ i = 128)
    (ha : allowed a) (hb : allowed b) (hc : allowed c) :
    ((z ++ y ++ x ++ op) &&& (mask c ++ mask b ++ mask a ++ i)) = (0 : BitVec 32) ↔
       x < a ∧ y < b ∧ z < c := by
  rw [← field x a ha, ← field y b hb, ← field z c hc]
  bv_decide

-- Separately checked immediate. A decrement followed by an unsigned
-- comparison rejects zero even though it wraps in the temporary register.
theorem repeatCap (k : BitVec 32) :
    k-1 ≤ 1048575 ↔ 1 ≤ k ∧ k ≤ 1048576 := by
  bv_decide

-- In a byte expression the assembler emits 256-limit. Every supported
-- limit is positive, so the expression also fits without truncation.
theorem tableEncoding (a : Byte) (ha : allowed a) :
    (BitVec.ofNat 8 (256 - a.toNat)) = mask a ∧ (256 - a.toNat) < 256 := by
  rcases ha with rfl | rfl | rfl | rfl <;> decide

-- For nonzero m, a bit scan forward must return a set bit j with all
-- lower bits clear. The scan is only used on the failure branch.
def scan (m j : BitVec 32) : Prop :=
  j < 32 ∧ (m &&& (1#32 <<< j)) ≠ 0 ∧ (m &&& ((1#32 <<< j) - 1)) = 0

theorem priority (op x y z a b c i : Byte) (j : BitVec 32)
    (h : op ≤ 0x45) (hi : i = 0 ∨ i = 128)
    (ha : allowed a) (hb : allowed b) (hc : allowed c)
    (s : scan ((z ++ y ++ x ++ op) &&& (mask c ++ mask b ++ mask a ++ i)) j) :
    j >>> 3 = (if x ≥ a then 1 else if y ≥ b then 2 else 3) ∧
    (x ≥ a ∨ y ≥ b ∨ z ≥ c) := by
  unfold scan mask at s
  unfold allowed at ha hb hc
  bv_decide

#print axioms tableEncoding
#print axioms priority
#print axioms field
#print axioms flag
#print axioms reserved
#print axioms packed
#print axioms repeatCap
end Emperor.Predicates
