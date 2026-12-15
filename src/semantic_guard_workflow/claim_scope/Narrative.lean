import Timeline
import Scope
import Discourse

/- Additional evidence about a reference. Read the same JSON rows as the
   existing Timeline check. The original four files remain executable by
   an already-open client with the old input schema. -/
namespace Narrative
open Lean
set_option autoImplicit false

structure Item where
  id : Nat
  event : Nat
  role : String
  term : String
  useKind : String
  site : String
  sign : String
  sense : String
  relation : String
  basis : List Nat
  clause : Option Timeline.Segment
  attribution : Option Timeline.Segment
  moment : Option Timeline.Segment
  occurrence : Option Timeline.Segment
  appliesAt : Option Timeline.Segment
  deriving FromJson

structure Input where
  rows : List Item
  deriving FromJson

/-- Adoption copies the cited meaning, never the authority of its source.
    Referring to a word only copies the headword; its former polarity may
    change or be withdrawn after the reference. -/
def pointsTo (prior r : Item) : Bool :=
  prior.id < r.id && prior.event < r.event &&
  !r.term.isEmpty && r.term == prior.term &&
  r.useKind == "assert" && r.role == "definition" &&
  if r.relation == "adopt" || r.relation == "exclude" then
    prior.role == "mention" && prior.useKind == "quote" &&
    prior.site == r.site && prior.sense == r.sense && !prior.sense.isEmpty &&
    (if r.relation == "adopt" then prior.sign == r.sign
     else prior.sign == "support" && r.sign == "exclude")
  else ["refer","carry"].contains r.relation

theorem later_never_basis (x y : Item) (h : y.id ≤ x.id) : pointsTo x y = false := by
  simp [pointsTo, Nat.not_lt.mpr h]

theorem separate_words (x y : Item) (h : y.term ≠ x.term) : pointsTo x y = false := by
  simp [pointsTo,h]

theorem adoption_requires_quotation (x y : Item) (adopt : y.relation = "adopt")
    (other : x.useKind ≠ "quote") : pointsTo x y = false := by
  simp [pointsTo,adopt,other]

theorem adoption_keeps_sign (x y : Item) (adopt : y.relation = "adopt")
    (ne : x.sign ≠ y.sign) : pointsTo x y = false := by simp [pointsTo,adopt,ne]

/-- A named choice is tied to the cited speaker. A pronoun or an
    ordinal can instead point to the previously selected quote. -/
def pointing (label : String) : Bool :=
  ["その","この","同じ","という","との","先ほどの","今の"].any fun p =>
    ["意味","意味づけ","定義","解釈","説明","語義","読み","読み方","用法","説","案"].any
      (fun word => p ++ word == label)

def sameAttribution (prior r : Item) : Bool :=
  let timeOK := r.moment.all fun date => prior.moment.any (·.exact == date.exact)
  timeOK && r.attribution.all (fun cue =>
    let label := cue.exact
    if label == "前者" then prior.id + 2 == r.id
    else if label == "後者" then prior.id + 1 == r.id
    else if pointing label then true
    else prior.attribution.any (·.exact == label))

theorem wrong_date_not_support (x y : Item) (stamp : Timeline.Segment)
    (date : y.moment = some stamp) (other : x.moment.any (·.exact == stamp.exact) = false) :
    sameAttribution x y = false := by simp [sameAttribution, date, other]

theorem different_literal_names (x y : Item) (cue speaker : Timeline.Segment)
    (citation : y.attribution = some cue) (declared : x.attribution = some speaker)
    (name : cue.exact ≠ "前者") (second : cue.exact ≠ "後者")
    (literal : pointing cue.exact = false)
    (different : speaker.exact ≠ cue.exact) : sameAttribution x y = false := by
  simp [sameAttribution,citation,declared,name,second,literal,different]

/-- Recount the original occurrences, including ones since withdrawn.
    Two meanings in the same reported clause are not two named turns. -/
def sameVoice (u v : Item) : Bool :=
  u.useKind == "quote" && u.term == v.term && u.event < v.event &&
  v.attribution.any (fun person => u.attribution.any (·.exact == person.exact))

def digitIndex (s : String) : Option Nat :=
  let groups := [["一","二","三","四","五","六","七","八","九","十"],
                 ["1","2","3","4","5","6","7","8","9","10"],
                 ["１","２","３","４","５","６","７","８","９","１０"]]
  groups.findSome? fun digits => digits.findIdx? (· ++ "回目" == s)

def chosenOccurrence (rows : List Item) (r : Item) (stamp : Timeline.Segment) : Option Nat := do
  let rank ← digitIndex stamp.exact
  let said := rows.filter (fun q => sameVoice q r)
  let selected ← (said.map (·.event)).eraseDups[rank]?
  match said.filter (fun x => x.event == selected) with
  | [one] => some one.id
  | _ => none

def occurrenceAgrees (rows : List Item) (prior r : Item) : Bool :=
  r.occurrence.all fun stamp =>
    r.clause.any (fun p => p.start ≤ stamp.start && stamp.stop ≤ p.stop) &&
    chosenOccurrence rows r stamp == some prior.id

theorem different_occurrence (rows : List Item) (old r : Item) (stamp : Timeline.Segment)
    (h : r.occurrence = some stamp) (wrong : chosenOccurrence rows r stamp ≠ some old.id) :
    occurrenceAgrees rows old r = false := by simp [occurrenceAgrees,h,wrong]

def located (text : String) (r : Item) : Bool :=
  r.attribution.all (Timeline.quoted text) && r.moment.all (Timeline.quoted text) &&
    r.occurrence.all (Timeline.quoted text) &&
    r.appliesAt.all (fun t => Timeline.quoted text t &&
      r.clause.any (fun p => p.start ≤ t.start && t.stop ≤ p.stop))

/-- A report alone supplies no use of a word. A later clause can
    explicitly refer back to its content without changing its type. -/
def explicitGloss (prev r : Item) : Bool :=
  prev.id + 1 == r.id && prev.event + 1 == r.event && r.relation == "gloss" &&
  prev.role == "report" && prev.term.isEmpty && prev.useKind.isEmpty &&
  !prev.sense.isEmpty && prev.sense == r.sense &&
  r.role == "definition" && r.term == "opening" && r.useKind == "assert" && r.sign == "support"

theorem not_a_report (a b : Item) (other : a.role ≠ "report") :
    explicitGloss a b = false := by simp [explicitGloss,other]

def copiedSpan (raw : Timeline.Input) (prev r : Item) : Bool :=
  if ["gloss","adopt","exclude"].contains r.relation then
    raw.rows[prev.id]?.any fun u => raw.rows[r.id]?.any fun v =>
      u.source.start == v.source.start && u.source.stop == v.source.stop && u.source.exact == v.source.exact
  else true

def justified (raw : Timeline.Input) (x : Input) (r : Item) : Bool :=
  match r.basis with
  | [] => r.relation.isEmpty && located raw.text r
  | [i] =>
    match x.rows[i]?, r.clause with
    | some prev, some p =>
      let earlier := raw.edits.filter (fun e => e.event < r.event)
      (pointsTo prev r || explicitGloss prev r) && copiedSpan raw prev r &&
        occurrenceAgrees x.rows prev r && located raw.text prev && located raw.text r &&
        (!(["adopt","exclude"].contains r.relation) || sameAttribution prev r) &&
        raw.rows[i]?.any (fun origin => Timeline.finalLife earlier origin == "active") &&
        Timeline.quoted raw.text p &&
        prev.clause.any (fun q => Timeline.quoted raw.text q && q.stop ≤ p.start)
    | _, _ => false
  | _ => false

theorem no_unexplained_reference (raw : Timeline.Input) (x : Input) (r : Item)
    (linked : r.relation.isEmpty = false) (empty : r.basis = []) :
    justified raw x r = false := by simp [justified,empty,linked]

def fromText (raw : Timeline.Input) (x : Input) :=
  let original := Timeline.fromText raw
  let bad := x.rows.filter fun r => !justified raw x r
  let ok := original.getObjValD "consistent" == Json.bool true &&
    x.rows.length == raw.rows.length && bad.isEmpty
  (original.setObjVal! "consistent" (toJson ok)).setObjVal! "broken_links" (toJson (bad.map (·.id)))

end Narrative

def discourseMain : IO Unit := do
  let stdin ← IO.getStdin
  let raw ← stdin.readToEnd
  let parsed : Except String Lean.Json := do
    let obj ← Lean.Json.parse raw
    if (obj.getObjVal? "reviews").isOk then
      return Discourse.batch (← Lean.fromJson? (← obj.getObjVal? "reviews"))
    if (obj.getObjVal? "text").isOk then
      return Narrative.fromText (← Lean.fromJson? obj) (← Lean.fromJson? obj)
    return Scope.run (← Lean.fromJson? obj)
  match parsed with
  | .ok result => IO.println result.compress
  | .error _ => throw (IO.userError "invalid internal scope input")
