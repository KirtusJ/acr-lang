import Std

namespace Emperor.Fold

def batches (n k : Nat) : Nat :=
  n / k + if n % k = 0 then 0 else 1

-- k is the largest chunk in bytes that fits the state and one u64 count.
theorem sizing (state r : Nat) (hs : 4 ≤ state) (hr : 0 < r)
    (h : state + 8 + r ≤ 256) :
    let k := ((248-state)/r)*r
    0 < k ∧ k ≤ 244 ∧ state + 8 + k ≤ 256 ∧ r ∣ k ∧ 256 < state + 8 + k + r := by
  dsimp only
  have he := Nat.mod_add_div (248 - state) r
  rw [Nat.mul_comm r] at he
  have hm := Nat.mod_lt (248 - state) hr
  exact ⟨by omega, by omega, by omega,
    ⟨(248 - state) / r, Nat.mul_comm _ _⟩, by omega⟩

theorem one_less (n k : Nat) (hn : 0 < n) (hk : 0 < k) :
    batches n k = batches (n - min n k) k + 1 := by
  by_cases h : k ≤ n
  · rw [Nat.min_eq_right h]
    calc
      batches n k = batches (n - k + k) k := by
        rw [Nat.sub_add_cancel h]
      _ = batches (n - k) k + 1 := by
        unfold batches
        rw [Nat.add_div_right _ hk, Nat.add_mod_right]
        omega
  · have hlt : n < k := by omega
    simp [batches, Nat.min_eq_left (Nat.le_of_lt hlt),
      Nat.div_eq_of_lt hlt, Nat.mod_eq_of_lt hlt, Nat.ne_of_gt hn]

theorem bound (n k : Nat) (hk : 0 < k) : batches n k ≤ n := by
  have he := Nat.mod_add_div n k
  have hq := Nat.mul_le_mul_right (n / k) hk
  rw [Nat.one_mul] at hq
  unfold batches
  split <;> omega

theorem block (n k r : Nat) (hn : r ∣ n) (hk : r ∣ k) (hr : 0 < r) :
    r ∣ min n k ∧ r ∣ (n-min n k) ∧
    min n k / r + (n - min n k) / r = n / r := by
  have hm : r ∣ min n k := by
    rcases Nat.le_total n k with h | h
    · rw [Nat.min_eq_left h]
      exact hn
    · rw [Nat.min_eq_right h]
      exact hk
  have hd : r ∣ (n - min n k) := by
    obtain ⟨a, ha⟩ := hn
    obtain ⟨b, hb⟩ := hm
    exact ⟨a - b, by rw [hb, ha, Nat.mul_sub]⟩
  refine ⟨hm, hd, ?_⟩
  apply Nat.eq_of_mul_eq_mul_left hr
  rw [Nat.mul_add, Nat.mul_div_cancel' hm, Nat.mul_div_cancel' hd,
    Nat.mul_div_cancel' hn]
  omega

/-- Abstract replies after the two interface probes. The caller supplies the
    engine and shape verdict. The update count fields are checked below. -/
structure Reply where
  spent : Nat
  accepted : Bool
  scalar : Nat
  stored : Nat

structure Publication where
  left : Nat
  count : Nat
  value : Nat

def refund (credit offer cost : Nat) : Nat :=
  credit - offer + (offer - cost)

theorem balance (credit offer cost used : Nat)
    (hg : credit + used < 2^64) (ho : offer ≤ credit) (hc : cost ≤ offer) :
    used + offer < 2^64 ∧
    refund credit offer cost + cost = credit ∧
    used + offer - (offer-cost) = used + cost ∧
    refund credit offer cost + (used + cost) = credit + used := by
  unfold refund
  omega

/-- Consume a trace of update replies followed by exactly one final reply.
    Only the completed trace can return a publication. Side effects of the
    caller, file identity and the meaning of the scalar are out of scope. -/
def publish (k r : Nat) : List Reply → Nat → Nat → Nat → Option Publication
  | [], _, _, _ => none
  | a :: tail, n, credit, count =>
    let offer := min 1048576 credit
    let left := refund credit offer a.spent
    if a.spent ≤ offer ∧ a.accepted = true then
      if n = 0 then
        if tail.isEmpty then some ⟨left,count,a.scalar⟩ else none
      else
        let take := min n k
        let total := count + take/r
        if a.scalar = total ∧ a.stored = total then
          publish k r tail (n-take) left total
        else none
    else none

def charges : List Reply → Nat
  | [] => 0
  | a :: tail => a.spent + charges tail

theorem completion (k r : Nat) (hk : 0 < k) (hr : 0 < r) (align : r ∣ k)
    (trace : List Reply) (n credit count : Nat) (out : Publication)
    (input : r ∣ n) (budget : credit < 2^64)
    (ok : publish k r trace n credit count = some out) :
    trace.length = batches n k + 1 ∧ out.count = count + n/r ∧
    out.left + charges trace = credit ∧
    ∀ a ∈ trace, a.accepted = true ∧ a.spent ≤ 1048576 := by
  induction trace generalizing n credit count with
  | nil => simp [publish] at ok
  | cons a tail ih =>
    simp only [publish] at ok
    split at ok
    · rename_i good
      have hm : min 1048576 credit ≤ credit := Nat.min_le_right _ _
      have hb : min 1048576 credit ≤ 1048576 := Nat.min_le_left _ _
      have ha : a.spent ≤ 1048576 := Nat.le_trans good.1 hb
      have left := (balance credit _ _ 0 (by omega) hm good.1).2.1
      split at ok
      · rename_i eof
        split at ok
        · rename_i final
          have empty : tail = [] := List.isEmpty_iff.mp final
          subst n tail
          cases ok
          simp [batches, charges, left, good.2, ha]
        · contradiction
      · rename_i more
        split at ok
        · obtain ⟨_, rest, total⟩ := block n k r input align hr
          obtain ⟨num, np, paid, yes⟩ := ih _ _ _ rest (by omega) ok
          have size := one_less n k (by omega) hk
          simp only [List.length_cons, charges]
          refine ⟨by omega, by omega, by omega, ?_⟩
          intro v hv
          rcases List.mem_cons.mp hv with hv | hv
          · subst v
            exact ⟨good.2,ha⟩
          exact yes v hv
        · contradiction
    · contradiction

theorem veto (k r : Nat) (hk : 0 < k) (hr : 0 < r) (align : r ∣ k)
    (trace : List Reply) (n credit count : Nat)
    (input : r ∣ n) (budget : credit < 2^64)
    (a : Reply) (member : a ∈ trace) (bad : a.accepted = false) :
    publish k r trace n credit count = none := by
  cases h : publish k r trace n credit count with
  | none => rfl
  | some out =>
    have good := (completion k r hk hr align trace n credit count out input budget h).2.2.2 a member
    simp [bad] at good

theorem capacity (k r : Nat) (hk : 0 < k) (hr : 0 < r) (align : r ∣ k)
    (trace : List Reply) (n credit : Nat) (out : Publication)
    (input : r ∣ n) (budget : credit < 2^64) (hn : n < 2^32)
    (ok : publish k r trace n credit 0 = some out) :
    trace.length + 2 < 2^64 ∧ out.count < 2^32 ∧ charges trace ≤ credit := by
  obtain ⟨num, np, paid, _⟩ := completion k r hk hr align trace n credit 0 out input budget ok
  have := bound n k hk
  have count := Nat.div_le_self n r
  omega

#print axioms capacity
#print axioms balance
#print axioms completion
#print axioms veto
#print axioms sizing
#print axioms one_less
#print axioms bound
#print axioms block

end Emperor.Fold
