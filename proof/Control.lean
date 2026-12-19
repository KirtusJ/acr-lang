import Std

/- Counts of cells fetched by profile 1. The relation deliberately forgets data,
   permits either branch and allows any early stop. A smaller prefix can be
   charged as if it had completed. No decoder or x86 correspondence is assumed. -/
namespace Emperor.Control

inductive Code where
  | empty
  | cell
  | seq (first second : Code)
  | branch (yes no : Code)
  | loop (limit : Nat) (body : Code)

def cost : Code → Nat
  | .empty => 0
  | .cell => 1
  | .seq a b => cost a + cost b
  | .branch a b => 2 + max (cost a) (cost b)
  | .loop k a => 1 + k * (cost a + 1)

-- The loop constructor with budget k+1 and a finished body adds the
-- body's charge and its END. The one opener is accounted for exactly
-- once by the remaining loop, including the zero-iteration base case.
inductive Fetch : Code → Nat → Prop where
  | stop : Fetch a 0
  | ordinary : Fetch .cell 1
  | beforeSecond : Fetch a n → Fetch (.seq a b) n
  | both : Fetch a n → Fetch b m → Fetch (.seq a b) (n + m)
  | skip : Fetch (.branch a b) 1
  | left : Fetch a n → d ≤ 1 → Fetch (.branch a b) (1 + n + d)
  | right : Fetch b m → d ≤ 1 → Fetch (.branch a b) (1 + m + d)
  | opener : Fetch (.loop k a) 1
  | partialBody : Fetch a n → Fetch (.loop (k+1) a) (1 + n)
  | iteration : Fetch a n → Fetch (.loop k a) m → Fetch (.loop (k+1) a) (n + 1 + m)

theorem upper {a n} (h : Fetch a n) : n ≤ cost a := by
  induction h with
  | stop => exact Nat.zero_le _
  | ordinary => exact Nat.le_refl _
  | beforeSecond _ ih => simp only [cost]; omega
  | both _ _ ih jh => simp only [cost]; omega
  | skip => simp only [cost]; omega
  | left _ _ ih => simp only [cost]; omega
  | right _ _ ih => simp only [cost]; omega
  | opener => simp only [cost]; omega
  | partialBody _ ih => simp only [cost, Nat.succ_mul]; omega
  | iteration _ _ ih jh =>
    simp only [cost, Nat.succ_mul] at jh ⊢
    omega

-- Sharp in this relaxation. A concrete program's data can preclude the worst arm.
theorem attained (a : Code) : Fetch a (cost a) := by
  induction a with
  | empty => exact .stop
  | cell => exact .ordinary
  | seq a b ih jh => exact .both ih jh
  | branch a b ih jh =>
    rcases Nat.le_total (cost a) (cost b) with h | h
    · have e : cost (.branch a b) = 1 + cost b + 1 := by simp only [cost]; omega
      rw [e]
      exact .right jh (Nat.le_refl 1)
    · have e : cost (.branch a b) = 1 + cost a + 1 := by simp only [cost]; omega
      rw [e]
      exact .left ih (Nat.le_refl 1)
  | loop k a ih =>
    induction k with
    | zero => simp only [cost, Nat.zero_mul]; exact .opener
    | succ k jh =>
      have e : cost (.loop (k+1) a) = cost a + 1 + cost (.loop k a) := by
        simp only [cost, Nat.succ_mul]; omega
      rw [e]
      exact .iteration ih jh

def cap := 1048576

theorem updateFits (p k w : Nat) (hp : p ≤ cap) (hk : k ≤ cap) (hw : w ≤ cap) :
    p + (1 + k * (w+1)) < 2^41 := by
  have h := Nat.mul_le_mul hk (Nat.add_le_add_right hw 1)
  unfold cap at *
  omega

theorem preflight {a n} (h : Fetch a n) (ok : cost a ≤ cap) : n ≤ cap :=
  Nat.le_trans (upper h) ok

-- Computing in a narrow accumulator risks confusing a huge bound with one.
example : 1 + (65536 : BitVec 32) * (65535 + 1) = 1 ∧
          cost (.loop 65536 (.loop 65534 .empty)) > cap := by decide

#print axioms upper
#print axioms attained
#print axioms updateFits
#print axioms preflight
end Emperor.Control
