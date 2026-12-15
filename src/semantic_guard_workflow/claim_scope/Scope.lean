import Resolve
import Impact
import Timeline

/- An audit over the supplied order and source bindings, never a permission
   check on real people. All state is local to one request. -/
namespace Scope
open Lean
set_option autoImplicit false

structure Key where
  kind : String
  subject : String
  slot : String
  scope : String
  time : String
  version : Nat
  deriving DecidableEq, FromJson, ToJson, Repr

/-- Dependencies required by a task independently of any IDs already known. -/
structure Need where
  key : Key
  value : String
  sign : String
  deriving FromJson, ToJson, DecidableEq, Repr

/-- The adapter verifies source identity, positions, chronology, and graph shape.
    Selection itself uses the immutable sequence below. -/
structure Event where
  id : String
  key : Key
  actor : String
  origin : String
  writer : String
  act : String
  binding : String
  directSpeech : Bool
  linkClear : Bool
  value : String
  sign : String
  multiplicity : String
  depends : List String
  needs : List Need
  selector : String
  refs : List String
  ordinal : Nat
  clarifies : String
  deriving FromJson, DecidableEq, Repr

structure Input where
  through_end : Bool
  events : List Event
  deriving FromJson

structure Entry where
  event : Event
  retired : Option (String × String) := none
  holds : List String := []
  provisional : Bool := false
  unmet : List Need := []
  deriving DecidableEq, Repr

structure Change where
  id : String
  state : String
  chosen : Option String
  held : List String
  deriving ToJson, Repr

structure Journal where
  entries : List Entry := []
  changes : List Change := []
  clarified : List String := []

def cited (e : Event) : Bool := e.act == "quote" || e.act == "ask"

def own (e : Event) : Bool :=
  (e.actor == "user" || e.actor == "ai") && e.origin == e.actor && e.writer == e.actor

def sameScope (e f : Event) := e.key.kind == f.key.kind && e.key.scope == f.key.scope

/-- Count a cited phrase neither as an assertion nor as a new position.
    A correction adds a revision to the record but does not renumber the source. -/
def numbered (e : Event) (xs : List Entry) : List Entry :=
  xs.filter fun x => sameScope e x.event && !cited x.event && x.event.act != "replace"

def choice (e : Event) (xs : List Entry) : List Entry :=
  if e.selector == "ordinal" then
    if e.ordinal == 0 then [] else ((numbered e xs)[e.ordinal-1]?).toList
  else if e.selector == "key" then
    xs.filter fun x => !cited x.event && x.retired.isNone && decide (x.event.key = e.key)
  else xs.filter fun x => e.refs.contains x.event.id

def direct (e : Event) (old : Entry) : Bool :=
  own e && !cited old.event && e.actor == old.event.actor && e.actor == old.event.writer &&
  (e.actor == "user" || old.event.act == "propose" || old.event.key.kind == "proposal" || old.provisional)

theorem own_draft_not_origin (e : Event) (x : Entry)
    (mine : own e = true) (role : e.actor = "ai")
    (actor : x.event.actor = "ai") (writer : x.event.writer = "ai") (p : x.event.act = "propose") :
    direct e x = true := by simp [direct,mine,role,actor,writer,p,cited]

theorem other_writer_protected (e : Event) (x : Entry) (diff : e.actor ≠ x.event.writer) :
    direct e x = false := by simp [direct,diff]

/-- Unknown selectors may span several subjects in the same conversation.
    They can hold work but cannot remove even a singleton candidate. -/
def possible (e : Event) (prior : Entry) : Bool :=
  sameScope e prior.event && !cited prior.event && prior.retired.isNone &&
  e.actor == prior.event.actor

def emptyChange (e : Event) (reason : String) : Change := ⟨e.id,reason,none,[]⟩

/-- An identifier and its description locate two live records. Neither
    description may silently replace the other. A stale or absent version
    alone does not place a different record on hold. -/
def divergent (e : Event) (found xs : List Entry) : Change :=
  let eligible := fun x : Entry => direct e x && x.retired.isNone
  let named := found.filter eligible
  let described := xs.filter fun x => eligible x && decide (x.event.key = e.key)
  let held := if named.isEmpty || described.isEmpty then []
              else ((named ++ described).map fun x => x.event.id).eraseDups
  ⟨e.id,"mismatch",none,held⟩

def resolveEdit (e : Event) (xs : List Entry) : Change :=
  let found := choice e xs
  let ambiguous := e.selector == "possible"
  let matchesKey := fun x : Entry => decide (x.event.key = e.key)
  let directMatches := found.filter fun x => matchesKey x && direct e x
  let viable := if ambiguous then found.filter (possible e)
                else directMatches.filter fun x => x.retired.isNone
  let ids := viable.map fun x => x.event.id
  let grounded := e.linkClear && viable.all (fun x => x.event.linkClear && x.event.binding == "explicit")
  let clear := !ambiguous && grounded && e.binding == "explicit" && found.length == viable.length
  let result := Resolve.resolve ⟨own e,clear,ids⟩
  if !own e || !e.directSpeech then emptyChange e "ignored"
  else if found.isEmpty then emptyChange e "missing"
  else if !ambiguous && !(found.any matchesKey) then divergent e found xs
  else if !ambiguous && directMatches.isEmpty then emptyChange e "ignored"
  else if viable.isEmpty then emptyChange e "inactive"
  else if result.state == "resolved" then ⟨e.id,"applied",result.chosen,[]⟩
  else ⟨e.id,"uncertain",none,result.held⟩

/-- Recheck identity at the point of mutation, independently of selection. -/
def touches (e : Event) (c : Change) (x : Entry) : Bool :=
  c.state == "applied" && c.chosen == some x.event.id && x.retired.isNone &&
  direct e x && e.directSpeech && e.linkClear && x.event.linkClear && x.event.binding == "explicit" &&
  e.binding == "explicit" && decide (e.key = x.event.key)

def update (e : Event) (c : Change) (x : Entry) : Entry :=
  if touches e c x then
    { x with retired := some (e.id, if e.act == "withdraw" then "withdrawn" else "superseded") }
  else if c.held.contains x.event.id &&
          (possible e x || (c.state == "mismatch" && direct e x && x.retired.isNone)) then
    { x with holds := x.holds ++ [e.id] }
  else x

def supplies (n : Need) (x : Entry) : Bool :=
  !cited x.event && x.retired.isNone && decide (n.key = x.event.key) &&
    n.value == x.event.value && n.sign == x.event.sign

def attach (prior : List Entry) (x : Entry) : Entry :=
  let suppliers := prior.filter fun old => x.event.needs.any fun n => supplies n old
  let missing := x.event.needs.filter fun n => !(prior.any (supplies n))
  let inputs := (x.event.depends ++ suppliers.map (·.event.id)).eraseDups
  { x with event := {x.event with depends := inputs}, unmet := (x.unmet ++ missing).eraseDups }

theorem must_match_scope (n : Need) (x : Entry) (h : n.key ≠ x.event.key) :
    supplies n x = false := by simp [supplies,h]

theorem must_match_polarity (n : Need) (x : Entry) (h : n.sign ≠ x.event.sign) :
    supplies n x = false := by simp [supplies,h]

theorem missing_input_reported (prior : List Entry) (x : Entry) (n : Need)
    (required : n ∈ x.event.needs) (absent : prior.any (supplies n) = false) :
    n ∈ (attach prior x).unmet := by simp [attach,required,absent]

theorem supplied_edge (prior : List Entry) (x old : Entry) (n : Need)
    (required : n ∈ x.event.needs) (earlier : old ∈ prior) (exactMatch : supplies n old = true) :
    old.event.id ∈ (attach prior x).event.depends := by
  simp only [attach,List.mem_eraseDups,List.mem_append,List.mem_map,List.mem_filter,List.any_eq_true]
  exact Or.inr ⟨old,⟨earlier,⟨n,required,exactMatch⟩⟩,rfl⟩

def successor (old : Entry) (e : Event) : Entry :=
  { event := {e with depends := (e.depends ++ old.event.depends).eraseDups}
    unmet := old.unmet
    provisional := old.provisional || old.event.act == "propose" || old.event.act == "infer" }

theorem proposal_stays_provisional (old : Entry) (e : Event)
    (h : old.event.act = "propose" ∨ old.event.act = "infer" ∨ old.provisional = true) :
    (successor old e).provisional = true := by
  rcases h with hp | hi | hv <;> simp_all [successor]

theorem inherited_input_kept (old : Entry) (e : Event) (id : String)
    (h : id ∈ old.event.depends) : id ∈ (successor old e).event.depends := by
  simp [successor,h]

/-- Only an applied edit to one of the disputed records can clarify
    this particular earlier edit. Other pending requests stay pending. -/
def clarifiesPrior (j : Journal) (e : Event) (d : Change) : Bool :=
  d.state == "applied" && e.selector == "id" && !e.clarifies.isEmpty &&
  !j.clarified.contains e.clarifies &&
  j.changes.any fun prior =>
    prior.id == e.clarifies && (prior.state == "uncertain" || prior.state == "mismatch") &&
    d.chosen.any (fun id => prior.held.contains id)

def release (id : String) (x : Entry) : Entry :=
  { x with holds := x.holds.filter (· != id) }

theorem preserves_other_holds (id reason : String) (x : Entry)
    (h : reason ≠ id) (member : reason ∈ x.holds) : reason ∈ (release id x).holds := by
  simp [release,h,member]

theorem clarification_preserves_history (id : String) (x : Entry) :
    (release id x).retired = x.retired ∧ (release id x).event = x.event := by
  exact ⟨rfl,rfl⟩

def step (j : Journal) (e : Event) : Journal :=
  if e.act == "withdraw" || e.act == "replace" then
    let raw := resolveEdit e j.entries
    let resolved := clarifiesPrior j e raw
    let decision := if e.clarifies.isEmpty || resolved then raw else emptyChange e "ignored"
    let updated := j.entries.map (update e decision)
    let kept := if resolved then updated.map (release e.clarifies) else updated
    let done := if resolved then e.clarifies :: j.clarified else j.clarified
    let next := if e.act == "replace" then
                  (j.entries.find? (touches e decision)).map fun old => attach j.entries (successor old e)
                else none
    ⟨kept ++ next.toList, j.changes ++ [decision], done⟩
  else {j with entries := j.entries ++ [attach j.entries {event := e}]}

def journal (events : List Event) := events.foldl step ({} : Journal)

def preliminary (x : Entry) : Bool :=
  x.provisional || x.event.act == "propose" || x.event.key.kind == "proposal" ||
  x.event.act == "infer" || x.event.actor != "user" || !own x.event

def comparable (x : Entry) : Bool :=
  !cited x.event && x.retired.isNone && !preliminary x && x.unmet.isEmpty && x.event.linkClear && x.holds.isEmpty && x.event.binding == "explicit"

def sameIssue (x y : Entry) : Bool :=
  comparable x && comparable y && decide (x.event.key = y.event.key)

def twoValues (x y : Entry) : Bool :=
  x.event.sign == "support" && y.event.sign == "support" && x.event.value != y.event.value

def both (n : String) (x y : Entry) : Bool :=
  x.event.multiplicity == n && y.event.multiplicity == n

/-- A different positive value is a contradiction only in a single-valued field. -/
def oppose (x y : Entry) : Bool :=
  sameIssue x y && ((x.event.sign != y.event.sign && x.event.value == y.event.value) ||
    (twoValues x y && both "single" x y))

def unresolvedValues (xs : List Entry) (x : Entry) : List String :=
  (xs.filter fun y => sameIssue x y && twoValues x y &&
    !both "single" x y && !both "multiple" x y).map fun y => y.event.id

theorem multiple_values_compatible (x y : Entry) (h : both "multiple" x y = true)
    (s : x.event.sign = y.event.sign) : oppose x y = false := by
  simp [both] at h
  simp [oppose,s,both,h.1]

theorem opposite_same_value (x y : Entry) (com : sameIssue x y = true)
    (s : x.event.sign ≠ y.event.sign) (v : x.event.value = y.event.value) :
    oppose x y = true := by simp [oppose,com,s,v]

def clashes (xs : List Entry) (x : Entry) : List String :=
  (xs.filter (oppose x)).map fun y => y.event.id

structure Mark where
  id : String
  state : String
  roots : List String
  clashes : List String
  deriving ToJson

def mark (tail : Bool) (xs : List Entry) (x : Entry) : Mark :=
  let i := x.event.id
  let disputes := clashes xs x
  let pending := unresolvedValues xs x
  match x.retired with
  | some (who,why) => ⟨i,why,[who],[]⟩
  | none =>
    if cited x.event then ⟨i,"quoted",[i],[]⟩
    else if !tail then ⟨i,"unconfirmed",(i :: x.holds ++ disputes ++ pending).eraseDups,disputes⟩
    else if !disputes.isEmpty then ⟨i,"conflict",(i :: x.holds ++ disputes).eraseDups,disputes⟩
    else if !x.unmet.isEmpty || !pending.isEmpty || !x.event.linkClear || !x.holds.isEmpty || x.event.binding != "explicit" || x.event.actor == "unknown" then
      ⟨i,"uncertain",(i :: x.holds ++ pending).eraseDups,[]⟩
    else if preliminary x then ⟨i,"candidate",[i],[]⟩
    else ⟨i,"active",[],[]⟩

def rows (tail : Bool) (xs : List Entry) : List Impact.Row :=
  xs.map fun x => ⟨x.event.id,x.event.depends,(mark tail xs x).roots⟩

/-- Marking a statement as affected cannot reactivate previous statements. -/
def classify (m : Mark) (inherited : List String) : String :=
  if (m.state == "active" || m.state == "candidate") && !inherited.isEmpty then "affected"
  else m.state

def result (xs : List Entry) (tail : Bool) (effects : List Impact.Result) (x : Entry) : Json :=
  let m := mark tail xs x
  let prior := effects.filter fun r => x.event.depends.contains r.id
  let inherited := (prior.flatMap Impact.Result.reasons).eraseDups
  let all := (effects.find? (fun r => r.id == m.id)).map Impact.Result.reasons
  Json.mkObj [("id",toJson m.id), ("state",toJson (classify m inherited)),
    ("reasons",toJson (all.getD [])), ("depends",toJson x.event.depends), ("unmet",toJson x.unmet), ("clashes",toJson m.clashes), ("value_checks",toJson (unresolvedValues xs x)), ("roots",toJson m.roots)]

def run (x : Input) : Json :=
  let j := journal x.events
  let propagation := Impact.assess (rows x.through_end j.entries)
  Json.mkObj [("claims",toJson (j.entries.map (result j.entries x.through_end propagation))),
    ("changes",toJson j.changes)]

theorem divergence_keeps_records (e : Event) (found xs : List Entry) (x : Entry) :
    (update e (divergent e found xs) x).retired = x.retired := by
  have h : touches e (divergent e found xs) x = false := by
    simp [touches,divergent]
  unfold update
  rw [h]
  split <;> first | contradiction | split <;> rfl

theorem uncertain_link_protected (e : Event) (c : Change) (x : Entry)
    (h : e.linkClear = false ∨ x.event.linkClear = false) :
    (update e c x).retired = x.retired := by
  have stop : touches e c x = false := by rcases h with h | h <;> simp [touches,h]
  unfold update
  rw [stop]
  split <;> first | contradiction | split <;> rfl

theorem unknown_link_no_dispute (x y : Entry) (h : x.event.linkClear = false) :
    oppose x y = false := by simp [oppose,sameIssue,comparable,h]

theorem event_unchanged (e : Event) (c : Change) (x : Entry) :
    (update e c x).event = x.event := by
  unfold update
  repeat' split
  all_goals rfl

theorem stable_numbering (e : Event) (c : Change) (xs : List Entry) :
    (xs.map (update e c)).map Entry.event = xs.map Entry.event := by
  simp [List.map_map,Function.comp_def,event_unchanged]

theorem no_cross_key (e : Event) (c : Change) (x : Entry)
    (h : e.key ≠ x.event.key) :
    (update e c x).retired = x.retired := by
  simp [update,touches,h]
  split <;> rfl

theorem only_explicit (e : Event) (c : Change) (x : Entry)
    (h : e.binding ≠ "explicit") : (update e c x).retired = x.retired := by
  have stop : touches e c x = false := by simp [touches,h]
  unfold update
  rw [stop]
  split <;> first | contradiction | split <;> rfl

theorem no_other_actor (e : Event) (c : Change) (x : Entry)
    (h : e.actor ≠ x.event.actor) : update e c x = x := by
  simp [update,touches,direct,possible,h]

theorem immutable_retirement (e : Event) (c : Change) (x : Entry)
    (h : x.retired ≠ none) : update e c x = x := by
  simp [update,touches,possible,h]

theorem no_incidental_change (e : Event) (c : Change) (x : Entry)
    (h : c.chosen ≠ some x.event.id) (g : x.event.id ∉ c.held) :
    update e c x = x := by simp [update,touches,h,g]

theorem no_invented_disagreement (x y : Entry) (h : x.event.key ≠ y.event.key) :
    oppose x y = false := by simp [oppose,sameIssue,h]

theorem active_uses_no_blocked_input (m : Mark) (prior : List String)
    (h : classify m prior = "active") : m.state = "active" ∧ prior = [] := by
  unfold classify at h
  split at h
  · contradiction
  · rename_i skip
    simp [h] at skip
    exact ⟨h,skip⟩

theorem never_reactivate (m : Mark) (prior : List String)
    (h : m.state = "withdrawn" ∨ m.state = "superseded") : classify m prior = m.state := by
  rcases h with h | h <;> simp [classify,h]

end Scope

def main : IO Unit := do
  let stdin ← IO.getStdin
  let raw ← stdin.readToEnd
  let parsed : Except String Lean.Json := do
    let obj ← Lean.Json.parse raw
    if (obj.getObjVal? "text").isOk then
      return Timeline.fromText (← Lean.fromJson? obj)
    return Scope.run (← Lean.fromJson? obj)
  match parsed with
  | .ok result => IO.println result.compress
  | .error _ => throw (IO.userError "invalid internal scope input")
