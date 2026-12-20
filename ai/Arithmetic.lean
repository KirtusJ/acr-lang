import Std.Tactic.BVDecide

namespace Emperor.Proposal

-- Algebra of the two shipped straight-line expressions. This file assumes
-- the loads, unsigned comparison, select and shift have their specified meaning.
def hi (a b : BitVec 64) := if a < b then b else a
def lo (a b : BitVec 64) := if a < b then a else b

theorem distance (a b : BitVec 64) :
    lo a b ≤ hi a b ∧
    hi a b - lo a b = (if a < b then b - a else a - b) := by
  unfold lo hi
  bv_decide

-- Compute with an extra carry bit on the right. Equality to the zero extension
-- of the 64-bit program and to the untruncated addition excludes wraparound.
theorem mean (a b : BitVec 64) :
    let l := a &&& b
    let r := (a ^^^ b) >>> 1
    let ideal := (a.zeroExtend 65 + b.zeroExtend 65) >>> 1
    (l + r).zeroExtend 65 = ideal ∧ l.zeroExtend 65 + r.zeroExtend 65 = ideal := by
  bv_decide

#print axioms distance
#print axioms mean
end Emperor.Proposal
