import Lean.Data.Json
import Production.Reading
import Chain.Preview

open Lean
namespace Production
set_option autoImplicit false

def nameOf : Relation → String
  | .shared => "shared"
  | .disjoint => "disjoint"
  | .unknown => "unknown"

def origin (r : Register) (cycles : IDs) (key : String) : Json :=
  let t := trace r cycles key
  Json.mkObj [("id",toJson t.id),("nodes",toJson (t.nodes.mergeSort)),("roots",toJson t.roots),
    ("unknown",toJson t.unknown),("cycles",toJson t.cycles),("complete",toJson t.complete)]

def compareCheck (r : Register) (cycles : IDs) (x : Trace) (check : String) : Json :=
  let y := trace r cycles check
  Json.mkObj [("id",toJson check),("relation",toJson (nameOf (relation x y))),
    ("roots",toJson (intersect x.roots y.roots)),
    ("shared_nodes",toJson (intersect x.nodes y.nodes).mergeSort)]

def audit (q : Json) : Except String Json := do
  let names ← q.getObjValAs? IDs "ids"
  let parents ← q.getObjValAs? (List Edge) "parents"
  let roots ← q.getObjValAs? IDs "roots"
  let unknown ← q.getObjValAs? IDs "unknown"
  let reg : Register := ⟨parents,roots,unknown⟩
  let cycles := cyclic parents (names.map fun id => (id,closure parents id))
  let facts ← q.getObjValAs? (List Json) "claims"
  let comparisons ← facts.mapM fun row => do
    let ident ← row.getObjValAs? String "id"
    let src ← row.getObjValAs? String "source"
    let checks ← row.getObjValAs? IDs "checks"
    let a := trace reg cycles src
    return Json.mkObj [("id",toJson ident),("source",toJson src),
      ("checks",toJson (checks.map (compareCheck reg cycles a)))]
  let seeds ← q.getObjValAs? IDs "changed"
  let outputs ← q.getObjValAs? IDs "outputs"
  let declared ← q.getObjValAs? (List Edge) "declared"
  let observed ← q.getObjValAs? (List Edge) "observed"
  let probes ← q.getObjValAs? (List Edge) "probes"
  let net := declared ++ observed
  let actual := downstream net seeds
  -- An isolated change may reveal an indirect dependency. Do not assert a direct edge.
  let hints := probes.filter (fun e => !(closure net e.1).contains e.2)
  let possible := net ++ hints
  let review := downstream possible seeds
  let delta := difference (intersect outputs review) (downstream declared seeds)
  let gap := missing declared observed
  let keys ← facts.mapM fun row => row.getObjValAs? String "id"
  let routes := (seeds ++ keys ++ outputs ++ (gap ++ hints).map Prod.snd).eraseDups.map fun source =>
    Json.mkObj [("from",toJson source),("to",toJson (intersect outputs (closure possible source)))]
  let usage := Json.mkObj [("missing",toJson gap),("probe_only",toJson hints),
    ("declared",toJson (intersect outputs (downstream declared seeds))),
    ("observed_reach",toJson (intersect outputs actual)),
    ("review",toJson (intersect outputs review)),("new",toJson delta),
    ("outside",toJson (difference outputs review)),("routes",toJson routes)]
  let reading ← q.getObjValAs? (List Json) "reading"
  let axes ← reading.mapM fun a => do
    return Axis.mk (← a.getObjValAs? String "axis") (← a.getObjValAs? IDs "before") (← a.getObjValAs? IDs "after")
  let draft ← q.getObjVal? "chain"
  let chain ← if draft == Json.null then pure Json.null else Chain.Preview.replay draft
  return Json.mkObj [("changed_axes",toJson (changedKeys axes)),("origins",toJson (names.map (origin reg cycles))),
    ("claims",toJson comparisons),("usage",usage),("chain",chain)]

end Production

def main : IO UInt32 := do
  let text ← (← IO.getStdin).readToEnd
  match Json.parse text >>= Production.audit with
  | .ok out => IO.println out.compress; return 0
  | .error _ => IO.eprintln "invalid production input"; return 2
