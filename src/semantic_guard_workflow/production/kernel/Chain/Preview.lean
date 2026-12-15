import Chain.Analyze
import Chain.Draft
import Chain.Links
import Lean.Data.Json

/-! 草案の欄の未記入、見本の有無、試した場合に結論が変わる未確認事項を区別して返す。 -/
namespace Chain.Preview
open Lean WorkVocabulary Chain.Analyze
set_option autoImplicit false
variable {n : Nat}

def observed (r : Draft.Reading n) (p : Draft.Rule n) : Json :=
  let verdict := match Draft.result r p with
    | .met => "met" | .unmet => "unmet" | .unconfirmed => "unconfirmed"
  let pairs := (List.finRange n).filterMap fun k => do
    -- A known field cannot be pivotal, by Draft.pivot_evidence.
    if (r k).isSome then none else
      let o ← Draft.pivot r p k
      return Json.mkObj [("field",toJson (k.val+1)),("pass",toJson (bits o)),
                         ("fail",toJson (bits (Draft.flip o k)))]
  Json.mkObj [("state",toJson verdict),
    ("pass",toJson ((Draft.model r p true).map bits)),("fail",toJson ((Draft.model r p false).map bits)),
    ("depends",toJson pairs)]

def formula (n : Nat) (data : Json) : Except String (Option (Draft.Rule n)) := do
  if data == Json.null then return none
  return some (← compile n (← fromJson? data))

def restricted (a b : Option (Draft.Rule n)) : Option (List String) := do
  let p ← a
  let q ← b
  return bitset fun o => p o && !(q o)

def reading (n : Nat) (data : Json) : Except String (Option (Draft.Reading n)) := do
  if data == Json.null then return none
  let choices ← data.getArr?
  let seq ← choices.mapM fun x => do
    if x == Json.null then pure none else return some (← x.getBool?)
  if h : seq.size = n then return some (fun i => seq[i.val]'(by omega))
  else throw "observation has wrong size"

def observationText (r : Draft.Reading n) : String :=
  String.ofList ((List.ofFn r).map fun v => match v with
    | none => '?' | some false => '0' | some true => '1')

def row (data : Json) : Except String Json := do
  let name ← data.getObjValAs? String "name"
  let fields ← data.getObjValAs? (List String) "fields"
  let n := fields.length
  check (0 < n && n ≤ 10 && fields.all (fun s => !s.trimAscii.isEmpty) && decide fields.Nodup) "fields"
  let ask ← formula n (← data.getObjVal? "request")
  let spec ← formula n (← data.getObjVal? "spec")
  let plan ← formula n (← data.getObjVal? "design")
  check (ask.isSome || spec.isSome || plan.isSome) "no written stage"
  let sample ← reading n (← data.getObjVal? "seen")
  let stages := [("request",ask),("spec",spec),("design",plan)]
  let combinations := stages.map fun (k,p) => (k,p.map bitset)
  let weakSpec := restricted spec ask
  let weakDesign := restricted plan spec
  let empty := combinations.filterMap fun (k,xs) =>
    if xs == some [] then some ("empty-" ++ k) else none
  let gaps := [("spec",weakSpec),("design",weakDesign)].filterMap fun (k,xs) =>
    if !(xs.getD []).isEmpty then some ("weak-" ++ k) else none
  let missed := stages.filterMap fun (k,p) => do
    let r ← sample
    let rule ← p
    if Draft.result r rule == .unmet then some ("miss-" ++ k) else none
  let measurements := sample.map fun r =>
    Json.mkObj (stages.map fun (k,p) => (k,toJson (p.map (observed r))))
  return Json.mkObj ([
    ("name",toJson name),("fields",toJson fields),("issues",toJson (empty ++ gaps ++ missed)),
    ("seen",toJson (sample.map observationText)),("observed",toJson measurements),
    ("unwritten",toJson (stages.filterMap fun (k,v) => if v.isNone then some k else none)),
    ("first-spec",toJson (weakSpec.bind List.head?)),("first-design",toJson (weakDesign.bind List.head?)),
    ("weak-spec",toJson weakSpec),("weak-design",toJson weakDesign),
    ("lost-at-spec",toJson (restricted ask spec)),("lost-at-design",toJson (restricted spec plan)),
    ("design-vs-request",toJson (restricted plan ask)),("lost-vs-request",toJson (restricted ask plan))]
    ++ combinations.map (fun (k,xs) => (k,toJson xs)))

def step (x : Json) : Except String Links.Step := do
  let op ← match ← x.getObjValAs? String "op" with
    | "and" => pure Flow.Connective.both
    | "or" => pure Flow.Connective.either
    | _ => throw "unknown connective"
  let expected ← match x.getObjVal? "expected" with
    | .ok raw => some <$> (fromJson? raw : Except String (List String))
    | .error _ => pure none
  return ⟨← x.getObjValAs? String "name",op,← x.getObjValAs? String "left",
    ← x.getObjValAs? String "right",expected⟩

def report (r : Links.Row) : Json :=
  let comparison := if r.expected.isNone then "unchecked" else
    if r.disagrees then "mismatch" else "matched"
  Json.mkObj [("name",toJson r.name),("value",toJson (r.value.map state)),
    ("computed",toJson (r.computed.map state)),("comparison",toJson comparison),
    ("expected",toJson r.expected),("reads",toJson r.reads),
    ("reasons",toJson (if r.value.isSome then r.reasons else [])),
    ("computed-reasons",toJson r.reasons),("invalid",toJson r.invalid),
    ("missing",toJson r.missing),("extra",toJson r.extra),("review",toJson r.review)]

def named (data : Json) : Except String Json := do
  let name ← data.getObjValAs? String "name"
  let sources ← data.getObjValAs? (List Json) "facts"
  let jobs ← data.getObjValAs? (List Json) "jobs"
  check (!sources.isEmpty && !jobs.isEmpty && sources.length ≤ 512 && jobs.length ≤ 512) "flow size"
  let facts ← sources.mapM fun x => do
    return (← x.getObjValAs? String "name",← finding (← x.getObjValAs? String "value"))
  let steps ← jobs.mapM step
  let labels := facts.map Prod.fst ++ steps.map Links.Step.name
  check (decide labels.Nodup && labels.all fun s => !s.trimAscii.isEmpty) "ambiguous name"
  let values := Links.analyze facts steps
  let unused := Links.diff (facts.map Prod.fst) (values.flatMap Links.Row.reads)
  return Json.mkObj [("name",toJson name),("jobs",toJson (values.map report)),
    ("wellFormed",toJson (values.all (·.invalid.isEmpty))),("unused",toJson unused)]

def replay (data : Json) : Except String Json := do
  let schema ← data.getObjValAs? String "schema"
  if schema == "production-chain/inputs-v1" then return ← Analyze.replay data
  check (schema == "production-chain/draft-v1") "input schema"
  let rs ← data.getObjValAs? (List Json) "rules"
  let fs ← data.getObjValAs? (List Json) "flow"
  check (rs.length+fs.length > 0 && rs.length+fs.length ≤ 256) "bad batch size"
  return Json.mkObj [("schema",toJson "production-chain/draft-results-v1"),
    ("rules",toJson (← rs.mapM row)),("flow",toJson (← fs.mapM named))]

end Chain.Preview
