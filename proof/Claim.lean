import Reserve

/- The intended type lives outside the theorem module. The file comparison in
   main is a deployment check on trusted local I/O, separate from this proof. -/
open Emperor.Reserve

theorem reserveAudit (xs : Bytes) (fuel : Nat) :
    (run image xs fuel).map Result.bytes =
      some (if xs.length ≠ 8 then
        put 4 12 ++ put 4 10 ++ List.replicate 280 0
      else if 1048576 < fuel then
        put 4 13 ++ put 4 4294967295 ++ List.replicate 280 0
      else if fuel < 7 then
        put 4 32 ++ put 4 (16+8*fuel) ++ put 4 fuel ++ List.replicate 276 0
      else
        put 4 0 ++ put 4 4294967295 ++ put 4 7 ++ put 4 0 ++
        put 8 (le xs &&& (le xs - 1)) ++ List.replicate 264 0) := by
  rw [wire]
  unfold expected
  split
  · rfl
  · split
    · rfl
    · split
      · simp only [Result.bytes, List.append_assoc]
        rfl
      · rfl

example (x bit : Nat) :
    (x &&& (x-1)).testBit bit = true ↔
      x.testBit bit = true ∧ ∃ j, j < bit ∧ x.testBit j = true := lowest x bit

#print axioms reserveAudit
#print axioms read_put
#print axioms resultLength

def main (args : List String) : IO Unit := do
  let [file] := args | throw (IO.userError "expected one program")
  let bs ← IO.FS.readBinFile file
  unless bs.data.toList == image do
    throw (IO.userError "reserve file mismatch")
  IO.println s!"checked {bs.size} program bytes"
