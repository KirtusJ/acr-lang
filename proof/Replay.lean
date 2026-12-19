import Lean.Replay
import Lean.Util.Path

/- Run on a newly produced object, with only its standard imports in the base.
   Recheck declarations through Lean's kernel. This uses the same kernel, and
   assumes trusted Lean objects produced locally. Never load untrusted files. -/
open Lean

def main (args : List String) : IO Unit := do
  let [file] := args | throw (IO.userError "expected one local object")
  initSearchPath (← findSysroot)
  let (m, _) ← readModuleData file
  let mut items : Std.HashMap Name ConstantInfo := {}
  for ci in m.constants do
    if items.contains ci.name then
      throw (IO.userError "duplicate definition")
    if let .axiomInfo _ := ci then
      unless ci.isUnsafe do throw (IO.userError s!"local axiom {ci.name}")
      IO.println s!"skipping unsafe axiom {ci.name}"
    items := items.insert ci.name ci
  for imp in m.imports do
    unless imp.module == `Std || imp.module == `Init do
      throw (IO.userError s!"additional import {imp.module}")
  let base ← importModules m.imports {}
  let checked ← Environment.replay items base
  for key in [`Emperor.Reserve.decoded, `Emperor.Reserve.rawContract, `Emperor.Reserve.lowest,
              `Emperor.Reserve.wire, `Emperor.Reserve.exactValue] do
    unless items.contains key && !base.contains key do
      throw (IO.userError s!"missing or inherited {key}")
    let some (.thmInfo _) := checked.find? key | throw (IO.userError s!"not replayed {key}")
    IO.println s!"checked {key}"
  IO.println s!"local constants {items.size}, skipped unsafe or partial {
    (m.constants.filter fun c => c.isUnsafe || c.isPartial).size}"
