import Construct

/- Consumer-facing claims checked independently of the byte file read.
   The I/O at the end checks that the actual fixed files are the ones named. -/
open Emperor.Construct

theorem constructAudit (candidate : Image) (k x : Fin M) :
    (run checker (query candidate k.val) = .ok 1 [] ↔
       candidate = ⟨0x11a5243a7, 0x80005, 0x105, k.val % 4294967296 * 4294967296 + 513,
         k.val / 4294967296 * 4294967296 + 131587, 0x2010110, 256⟩) ∧
    (run checker (query candidate k.val) = .ok 1 [] →
      run maker (arg k.val) = .ok 56 candidate.stores ∧
      run candidate.words (arg x.val) =
        if x.val + k.val < 18446744073709551616
        then .ok (x.val+k.val) [] else .overflow) :=
  ⟨accepted candidate k.val k.isLt, chain candidate k.val x k.isLt⟩

#print axioms constructAudit

def main (args : List String) : IO Unit := do
  let [m,c] := args | throw (IO.userError "maker and checker files required")
  let a ← IO.FS.readBinFile m
  let b ← IO.FS.readBinFile c
  unless a.data.toList == wire maker do throw (IO.userError "maker mismatch")
  unless b.data.toList == wire checker do throw (IO.userError "checker mismatch")
  IO.println s!"matched {a.size} and {b.size} bytes"
