import Lean.Data.Json
import ClaimScope.Narrative
import Production.Reading
import Chain.Preview
import Epistemic.Evidence
import Epistemic.Invalidation

open Lean
set_option autoImplicit false

namespace SemanticGuardKernel

private def nameOf : Production.Relation → String
  | .shared => "shared"
  | .disjoint => "disjoint"
  | .unknown => "unknown"

private def origin (r : Production.Register) (cycles : Production.IDs) (key : String) : Json :=
  let t := Production.trace r cycles key
  Json.mkObj [
    ("id", toJson t.id),
    ("nodes", toJson (t.nodes.mergeSort)),
    ("roots", toJson t.roots),
    ("unknown", toJson t.unknown),
    ("cycles", toJson t.cycles),
    ("complete", toJson t.complete)
  ]

private def compareCheck (r : Production.Register) (cycles : Production.IDs)
    (x : Production.Trace) (check : String) : Json :=
  let y := Production.trace r cycles check
  Json.mkObj [
    ("id", toJson check),
    ("relation", toJson (nameOf (Production.relation x y))),
    ("roots", toJson (Production.intersect x.roots y.roots)),
    ("shared_nodes", toJson (Production.intersect x.nodes y.nodes).mergeSort)
  ]

def auditProduction (q : Json) : Except String Json := do
  let names ← q.getObjValAs? Production.IDs "ids"
  let parents ← q.getObjValAs? (List Production.Edge) "parents"
  let roots ← q.getObjValAs? Production.IDs "roots"
  let unknown ← q.getObjValAs? Production.IDs "unknown"
  let reg : Production.Register := ⟨parents, roots, unknown⟩
  let cycles := Production.cyclic parents (names.map fun id => (id, Production.closure parents id))
  let facts ← q.getObjValAs? (List Json) "claims"
  let comparisons ← facts.mapM fun row => do
    let ident ← row.getObjValAs? String "id"
    let src ← row.getObjValAs? String "source"
    let checks ← row.getObjValAs? Production.IDs "checks"
    let a := Production.trace reg cycles src
    return Json.mkObj [
      ("id", toJson ident),
      ("source", toJson src),
      ("checks", toJson (checks.map (compareCheck reg cycles a)))
    ]
  let seeds ← q.getObjValAs? Production.IDs "changed"
  let outputs ← q.getObjValAs? Production.IDs "outputs"
  let declared ← q.getObjValAs? (List Production.Edge) "declared"
  let observed ← q.getObjValAs? (List Production.Edge) "observed"
  let probes ← q.getObjValAs? (List Production.Edge) "probes"
  let net := declared ++ observed
  let actual := Production.downstream net seeds
  let hints := probes.filter (fun e => !(Production.closure net e.1).contains e.2)
  let possible := net ++ hints
  let review := Production.downstream possible seeds
  let delta := Production.difference (Production.intersect outputs review) (Production.downstream declared seeds)
  let gap := Production.missing declared observed
  let keys ← facts.mapM fun row => row.getObjValAs? String "id"
  let routes := (seeds ++ keys ++ outputs ++ (gap ++ hints).map Prod.snd).eraseDups.map fun source =>
    Json.mkObj [
      ("from", toJson source),
      ("to", toJson (Production.intersect outputs (Production.closure possible source)))
    ]
  let usage := Json.mkObj [
    ("missing", toJson gap),
    ("probe_only", toJson hints),
    ("declared", toJson (Production.intersect outputs (Production.downstream declared seeds))),
    ("observed_reach", toJson (Production.intersect outputs actual)),
    ("review", toJson (Production.intersect outputs review)),
    ("new", toJson delta),
    ("outside", toJson (Production.difference outputs review)),
    ("routes", toJson routes)
  ]
  let reading ← q.getObjValAs? (List Json) "reading"
  let axes ← reading.mapM fun a => do
    return Production.Axis.mk
      (← a.getObjValAs? String "axis")
      (← a.getObjValAs? Production.IDs "before")
      (← a.getObjValAs? Production.IDs "after")
  let draft ← q.getObjVal? "chain"
  let chain ← if draft == Json.null then pure Json.null else Chain.Preview.replay draft
  return Json.mkObj [
    ("changed_axes", toJson (Production.changedKeys axes)),
    ("origins", toJson (names.map (origin reg cycles))),
    ("claims", toJson comparisons),
    ("usage", usage),
    ("chain", chain)
  ]

def dispatch (root : Json) : Except String Json := do
  let op ← root.getObjValAs? String "operation"
  let payload ← root.getObjVal? "payload"
  match op with
  | "claim_scope" => ClaimScope.dispatch payload
  | "production" => auditProduction payload
  | "epistemic_evidence" => Epistemic.Evidence.checkObligationJson payload
  | "epistemic_invalidation" => Epistemic.Invalidation.invalidationJson payload
  | _ => throw "unsupported kernel operation"

end SemanticGuardKernel

def main : IO UInt32 := do
  let text ← (← IO.getStdin).readToEnd
  match Json.parse text >>= SemanticGuardKernel.dispatch with
  | .ok out => IO.println out.compress; return 0
  | .error _ => IO.eprintln "invalid kernel input"; return 2
