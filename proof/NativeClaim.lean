import Std

/- Abstract model of native/x64/examples/claim.emx. Attempts are ordered by
   their decisions on one word with a fixed cap. Every write comes from the
   list. Snapshots and increments are arbitrary natural numbers. This model
   assumes an atomic comparison and update. It does not establish x86-64
   instruction semantics, the origin of a snapshot, or progress of retries. -/
namespace Emperor.NativeClaim

def maxWord : Nat := UInt64.size - 1

structure Attempt where
  snapshot : Nat
  units : Nat

structure Outcome where
  status : Nat
  word : Nat

-- The blind variant skips only the comparison at publication.
inductive Publication where
  | compare
  | blind
deriving DecidableEq

def step (mode : Publication) (cap current : Nat) (a : Attempt) : Outcome :=
  let proposed := a.snapshot + a.units
  if proposed > maxWord then ⟨33, current⟩
  else if proposed > cap then ⟨37, current⟩
  else if mode = .compare ∧ a.snapshot ≠ current then ⟨39, current⟩
  else ⟨0, proposed⟩

-- Arithmetic failure takes priority even when the snapshot is stale.
theorem status (cap current : Nat) (a : Attempt) :
    let proposed := a.snapshot + a.units
    (step .compare cap current a).status =
      if proposed ≤ maxWord then
        if proposed ≤ cap then
          if a.snapshot = current then 0 else 39
        else 37
      else 33 := by
  dsimp only [step]
  split
  next over => rw [if_neg (Nat.not_le_of_gt over)]
  next fits =>
    rw [if_pos (Nat.le_of_not_gt fits)]
    split
    next above => rw [if_neg (Nat.not_le_of_gt above)]
    next below =>
      rw [if_pos (Nat.le_of_not_gt below)]
      split
      next stale => rw [if_neg stale.2]
      next fresh =>
        have same : a.snapshot = current :=
          Decidable.byContradiction fun stale => fresh ⟨rfl, stale⟩
        rw [if_pos same]

theorem decision (cap current : Nat) (a : Attempt) :
    let r := step .compare cap current a
    if r.status = 0 then
      r.word = current + a.units ∧ r.word ≤ cap ∧ r.word ≤ maxWord
    else r.word = current := by
  dsimp only [step]
  split
  · rfl
  split
  · rfl
  split
  · rfl
  next fits below fresh =>
    have same : a.snapshot = current :=
      Decidable.byContradiction fun stale => fresh ⟨rfl, stale⟩
    exact ⟨congrArg (· + a.units) same, Nat.le_of_not_gt below, Nat.le_of_not_gt fits⟩

structure Totals where
  word : Nat
  accepted : Nat
deriving DecidableEq

-- Count units by returned status, independently of the contents of the word.
def run (mode : Publication) (cap : Nat) : Nat → List Attempt → Totals
  | current, [] => ⟨current, 0⟩
  | current, a :: rest =>
    let r := step mode cap current a
    let t := run mode cap r.word rest
    ⟨t.word, (if r.status = 0 then a.units else 0) + t.accepted⟩

theorem conservation (cap initial : Nat) (attempts : List Attempt) :
    let t := run .compare cap initial attempts
    t.word = initial + t.accepted := by
  induction attempts generalizing initial with
  | nil => rfl
  | cons a rest ih =>
    have h := decision cap initial a
    dsimp only [run] at h ⊢
    rw [ih]
    split at h
    next ok => rw [if_pos ok, h.1, Nat.add_assoc]
    next failed => rw [if_neg failed, h, Nat.zero_add]

theorem bounded (cap initial : Nat) (attempts : List Attempt)
    (start : initial ≤ cap) (fits : initial ≤ maxWord) :
    let t := run .compare cap initial attempts
    t.word ≤ cap ∧ t.word ≤ maxWord := by
  induction attempts generalizing initial with
  | nil => exact ⟨start, fits⟩
  | cons a rest ih =>
    have h := decision cap initial a
    dsimp only [run] at h ⊢
    split at h
    · exact ih _ h.2.1 h.2.2
    · rw [h]
      exact ih initial start fits

-- Two callers read zero before either publishes. A blind store allows both
-- to report success for the single available unit while the word stays at one.
theorem blind_loses_update :
    let attempts : List Attempt := [⟨0, 1⟩, ⟨0, 1⟩]
    run .compare 1 0 attempts = ⟨1, 1⟩ ∧ run .blind 1 0 attempts = ⟨1, 2⟩ := by
  decide

#print axioms status
#print axioms decision
#print axioms conservation
#print axioms bounded
#print axioms blind_loses_update

end Emperor.NativeClaim
