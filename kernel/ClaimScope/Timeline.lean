import Std
import Lean.Data.Json

/- Candidate-level checks only. Activation is never an attribution of intent. -/
namespace Timeline
open Lean
set_option autoImplicit false

structure Segment where
  start : Nat
  stop : Nat
  exact : String
  deriving FromJson

structure Item where
  id : Nat
  event : Nat
  role : String
  life : String
  useKind : String
  endEvent : Option Nat
  group : Nat
  site : String
  term : String
  sign : String
  number : Option Nat
  source : Segment
  deriving FromJson

structure Edit where
  event : Nat
  action : String
  role : String
  method : String
  ordinal : Nat
  site : String
  term : String
  sign : String
  chosen : List Nat
  before : List String
  after : List String
  source : Segment
  deriving FromJson

structure Input where
  text : String
  rows : List Item
  edits : List Edit
  deriving FromJson

def quoted (s : String) (p : Segment) : Bool :=
  p.start < p.stop && p.stop ≤ s.length &&
  String.ofList ((s.toList.drop p.start).take (p.stop-p.start)) == p.exact

def transition (action method life : String) (chosen : Bool) : String :=
  if !chosen || life != "active" then life
  else if method == "uncertain" || action == "pause" then "on_hold"
  else if action == "withdraw" then "withdrawn"
  else "replaced"

theorem protected_when_unselected (a m x : String) :
    transition a m x false = x := by simp [transition]

theorem no_revival (a m x : String) (selected : Bool) (old : x ≠ "active") :
    transition a m x selected = x := by simp [transition, old]

theorem no_deletion_on_doubt (a : String) :
    transition a "uncertain" "active" true = "on_hold" := rfl

def pool (rows : List Item) (e : Edit) :=
  rows.filter fun r => r.event < e.event &&
    (if ["mention","ask","hypothesis"].contains e.role then
       r.role == "mention" && (e.role == "mention" || e.role == r.useKind)
     else if e.role == "sentence" then true
     else (["definition","report","request"].contains r.role || (r.role == "unknown" && r.number.isSome)) &&
       (e.role.isEmpty || r.role == e.role))

/-- Test the indicated occurrence, not just the set of surviving senses.
    A shared predicate can give several rows the same original number. -/
def inScope (e : Edit) (r : Item) : Bool :=
  (e.site.isEmpty || e.site == r.site) &&
  (e.term.isEmpty || e.term == r.term) &&
  (e.sign.isEmpty || e.sign == r.sign)

theorem distinct_site_protected (e : Edit) (r : Item) (h : e.site.isEmpty = false)
    (ne : e.site ≠ r.site) : inScope e r = false := by simp [inScope,h,ne]

theorem distinct_term_protected (e : Edit) (r : Item) (h : e.term.isEmpty = false)
    (ne : e.term ≠ r.term) : inScope e r = false := by simp [inScope,h,ne]

theorem distinct_sign_protected (e : Edit) (r : Item) (h : e.sign.isEmpty = false)
    (ne : e.sign ≠ r.sign) : inScope e r = false := by simp [inScope,h,ne]

def numbered (items : List Item) (e : Edit) (r : Item) : Bool :=
  let groups := (items.map (·.group)).eraseDups
  if e.method == "index" then e.ordinal > 0 && groups[e.ordinal - 1]? == some r.group
  else if e.method == "number" then r.number == some e.ordinal
  else if e.method == "occurrence" then r.site == "occurrence:" ++ toString e.ordinal
  else if e.method == "tail" then (groups.drop (groups.length - e.ordinal)).contains r.group
  else true

def consistent (rows : List Item) (e : Edit) : Bool :=
  let earlier := rows.filter (fun r => r.event < e.event)
  let candidates := pool rows e
  let positions := e.chosen.all fun i =>
    candidates.any fun r => r.id == i && inScope e r && numbered candidates e r
  let expected := e.before.zipIdx.map fun (life,i) =>
    transition e.action e.method life (e.chosen.contains i)
  earlier.length == e.before.length && e.chosen.eraseDups == e.chosen && positions &&
    expected == e.after

def finalLife (changes : List Edit) (r : Item) :=
  changes.foldl (fun state e =>
    if r.event < e.event then transition e.action e.method state (e.chosen.contains r.id)
    else state) "active"

def focusLost (r : Item) (before : Option Nat) : Bool :=
  r.life == "out_of_focus" && r.role == "definition" && r.term == "opening" &&
    r.endEvent.any fun n => n > r.event && before.all (n ≤ ·)

def chronological (changes : List Edit) (items : List Item) (e : Edit) : Bool :=
  let previous := changes.filter (fun prior => prior.event < e.event)
  let history := (items.filter (fun r => r.event < e.event)).map fun r =>
    let prior := finalLife previous r
    if prior == "active" && focusLost r (some e.event) then "out_of_focus" else prior
  history == e.before

def fromText (x : Input) :=
  let exact := x.rows.all (fun r => quoted x.text r.source) && x.edits.all (fun e => quoted x.text e.source)
  let numbered := x.rows.map (·.id) == List.range x.rows.length
  let mismatch := x.edits.filter fun e => !consistent x.rows e || !chronological x.edits x.rows e
  let wrong := x.rows.filter fun r =>
    let v := finalLife x.edits r
    r.life != v && !(v == "active" && focusLost r none)
  let ok := exact && numbered && mismatch.isEmpty && wrong.isEmpty
  Json.mkObj [("consistent",toJson ok),("anchors",toJson exact),("order",toJson numbered),
    ("edits",toJson (mismatch.map (·.event))),("rows",toJson (wrong.map (·.id)))]

end Timeline
