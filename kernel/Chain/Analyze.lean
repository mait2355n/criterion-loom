import Lean.Data.Json
import Chain.Flow
import Chain.Delta

/-! 明示した小さな式と作業順の再生。期待値や理由は入力に取らない。 -/
namespace Chain.Analyze
open Lean WorkVocabulary
set_option autoImplicit false

abbrev Clauses := List (List Int)

def check (ok : Bool) (message : String) : Except String Unit :=
  if ok then pure () else throw message

def bits {n : Nat} (o : Output n) : String :=
  String.ofList ((List.ofFn o).map fun b => if b then '1' else '0')

def bitset {n : Nat} (pred : Output n → Bool) : List String :=
  ((assignments n).filter pred).map bits

/-- 読み替えは符号付きの番号だけに限る。0や範囲外の番号を否定や既定値にしない。 -/
def literal (n : Nat) (x : Int) : Except String (Output n → Bool) := do
  if h : 0 < x.natAbs ∧ x.natAbs ≤ n then
    let k : Fin n := ⟨x.natAbs-1,by omega⟩
    return fun o => if x < 0 then !(o k) else o k
  else throw ("field reference out of range: " ++ toString x)

def compile (n : Nat) (x : Clauses) : Except String (Output n → Bool) := do
  check (x.length ≤ 128 && x.all (fun c => c.length ≤ 40)) "expression too large"
  let terms ← x.mapM (fun clause => clause.mapM (literal n))
  return fun o => terms.any fun l => l.all fun k => k o

def contractRow (j : Json) : Except String Json := do
  let name ← j.getObjValAs? String "name"
  let fields ← j.getObjValAs? (List String) "fields"
  let n := fields.length
  check (0 < n && n ≤ 10) "require 1 to 10 fields"
  check (fields.all (fun s => !s.trimAscii.isEmpty) && decide fields.Nodup) "ambiguous field"
  let ask ← compile n (← j.getObjValAs? Clauses "request")
  let spec ← compile n (← j.getObjValAs? Clauses "spec")
  let design ← compile n (← j.getObjValAs? Clauses "design")
  let seen ← j.getObjValAs? (List Bool) "seen"
  if h : seen.length = n then
    let actual : Output n := fun k => seen[k.val]'(by omega)
    let c : Contract (Output n) := ⟨ask,spec,design⟩
    let a := c.analyze
    let bad := (a.problems ++ c.test actual).map Fault.tag
    return Json.mkObj [
      ("name",toJson name),("issues",toJson bad),("seen",toJson (bits actual)),
      ("first-spec",toJson (a.weakSpec.map bits)),("first-design",toJson (a.weakDesign.map bits)),
      ("lost-at-spec",toJson (bitset fun x => ask x && !(spec x))),
      ("lost-at-design",toJson (bitset fun x => spec x && !(design x))),
      ("weak-spec",toJson (bitset fun x => spec x && !(ask x))),
      ("weak-design",toJson (bitset fun x => design x && !(spec x))),
      ("request",toJson (bitset ask)),("spec",toJson (bitset spec)),
      ("design",toJson (bitset design))]
  else throw "observation has the wrong arity"

def finding : String → Except String Finding
  | "met" => pure .met
  | "unmet" => pure .unmet
  | "missing" => pure .missing
  | "conflict" => pure .conflict
  | "unconfirmed" => pure .unconfirmed
  | other => throw ("unknown state " ++ other)

def state : Finding → String
  | .met => "met"
  | .unmet => "unmet"
  | .missing => "missing"
  | .conflict => "conflict"
  | .unconfirmed => "unconfirmed"

def job (x : Json) : Except String Flow.Job := do
  let [op,a,b] := (← x.getArr?).toList | throw "job needs a connective and two references"
  let kind ← match ← op.getStr? with
    | "and" => pure Flow.Connective.both
    | "or" => pure Flow.Connective.either
    | _ => throw "unknown connective"
  return ⟨kind,← a.getNat?,← b.getNat?⟩

def node (x : Flow.Node) : Json := Json.mkObj [
  ("value",toJson (x.value.map state)),("reads",toJson x.reads),("reasons",toJson x.reasons),
  ("invalid",toJson x.invalid)]

def flowRow (j : Json) : Except String Json := do
  let name ← j.getObjValAs? String "name"
  let facts ← (← j.getObjValAs? (List String) "facts").mapM finding
  let jobs ← (← j.getObjValAs? (List Json) "jobs").mapM job
  check (!facts.isEmpty && !jobs.isEmpty && facts.length ≤ 512 && jobs.length ≤ 512) "bad flow size"
  let outcome := Flow.analyze facts jobs
  return Json.mkObj [("name",toJson name),("jobs",toJson (outcome.map node)),
    ("wellFormed",toJson (outcome.all (·.invalid.isEmpty)))]

def replay (data : Json) : Except String Json := do
  let schema ← data.getObjValAs? String "schema"
  check (schema == "production-chain/inputs-v1") "input schema"
  let rules ← data.getObjValAs? (List Json) "rules"
  let flow ← data.getObjValAs? (List Json) "flow"
  check (rules.length + flow.length > 0 && rules.length + flow.length ≤ 256) "bad batch size"
  let rs ← rules.mapM contractRow
  let fs ← flow.mapM flowRow
  return Json.mkObj [("schema",toJson "production-chain/results-v1"),
    ("rules",toJson rs),("flow",toJson fs)]
end Chain.Analyze
