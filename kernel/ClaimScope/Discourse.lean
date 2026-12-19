import Std
import Lean.Data.Json
import ClaimScope.Timeline

/- Resolve a *proposed parse*, not a speaker's identity or an authorization.
   A slot refers to the original decision, even after withdrawal or revision.
   Frames and links are retained so that every transition can be inspected. -/
namespace Discourse
open Lean
set_option autoImplicit false

structure Source where
  id : String
  actor : String
  text : String
  deriving FromJson

structure Frame where
  source : Nat
  start : Nat
  stop : Nat
  exact : String
  voice : String
  op : String
  subject : String
  sign : String
  period : String
  version : Nat
  ordinal : Nat
  immediate : Bool
  label : Option String
  reported_by : Option Timeline.Segment
  deriving FromJson

structure Input where
  sources : List Source
  frames : List Frame
  subjects : List String
  deriving FromJson

structure Slot where
  original : Nat
  latest : Nat
  subject : String
  actor : String
  sign : String
  version : Nat
  state : String
  deriving ToJson, Repr, DecidableEq

structure Edge where
  atFrame : Nat
  basis : List Nat
  effect : String
  deriving ToJson

structure History where
  slots : List Slot := []
  links : List Edge := []
  holds : List String := []
  topics : List (Nat × Frame) := []
  names : List (Nat × Frame) := []

def soundSpan (xs : List Source) (f : Frame) : Bool :=
  match xs[f.source]? with
  | none => false
  | some src => Timeline.quoted src.text ⟨f.start, f.stop, f.exact⟩ &&
    f.reported_by.all (fun name => f.start ≤ name.start && name.stop ≤ f.stop &&
      Timeline.quoted src.text name)

def say (xs : List Source) (f : Frame) : String :=
  (xs[f.source]?.map Source.actor).getD ""

def speaks (xs : List Source) (actor : String) (f : Frame) : Bool :=
  f.voice == "self" && say xs f == actor && actor != "unknown"

def direction (s : String) : Bool := s == "support" || s == "exclude"

def live (s : Slot) := s.state == "current" || s.state == "past"

def matching (actor : String) (f : Frame) (s : Slot) : Bool :=
  s.actor == actor && live s && (f.subject.isEmpty || f.subject == s.subject) &&
    (f.version == 0 || f.version == s.version)

/-- Ordinals never count quoted or merely proposed choices. Location is
    resolved before matching the name, and never renumbered by retirement. -/
def targets (h : History) (actor : String) (f : Frame) (idx : Nat) : List Slot :=
  let numbered := h.slots.filter (fun s => s.state != "attributed")
  let xs := if f.ordinal == 0 then h.slots else numbered[f.ordinal - 1]?.toList
  xs.filter fun s => matching actor f s && (!f.immediate || s.latest + 1 == idx)

def revise (frame : Nat) (f : Frame) (picked : Slot) (s : Slot) : Slot :=
  if s.original != picked.original || !live s then s
  else if f.op == "cancel" then {s with latest := frame, state := "withdrawn"}
  else if f.op == "maintain" then {s with latest := frame, state := "current"}
  else if f.op == "revise" && direction f.sign then
    {s with latest := frame, state := "current", sign := f.sign}
  else s

theorem untouched (frame : Nat) (f : Frame) (picked s : Slot)
    (h : s.original ≠ picked.original) : revise frame f picked s = s := by
  simp [revise,h]

theorem retired_stays_retired (i : Nat) (f : Frame) (x s : Slot)
    (h : s.state = "withdrawn") : revise i f x s = s := by
  simp [revise,live,h]

theorem stable_number (i : Nat) (f : Frame) (x s : Slot) :
    (revise i f x s).original = s.original := by
  unfold revise
  repeat' split
  all_goals rfl

theorem revision_keeps_identity (i : Nat) (f : Frame) (x s : Slot) :
    let result := revise i f x s
    result.subject = s.subject ∧ result.actor = s.actor ∧ result.version = s.version := by
  unfold revise
  repeat' split
  all_goals exact ⟨rfl,rfl,rfl⟩

theorem maintains_direction (i : Nat) (f : Frame) (x s : Slot)
    (h : f.op = "maintain") : (revise i f x s).sign = s.sign := by
  simp [revise,h]
  split <;> rfl

theorem no_version_leak (actor : String) (f : Frame) (s : Slot)
    (hv : f.version ≠ 0) (h : f.version ≠ s.version) : matching actor f s = false := by
  simp [matching,hv,h]

theorem no_other_speaker (actor : String) (f : Frame) (s : Slot)
    (h : s.actor ≠ actor) : matching actor f s = false := by simp [matching,h]

def record (h : History) (i : Nat) (refs : List Nat) (why : String) : History :=
  {h with links := h.links ++ [⟨i,refs,why⟩]}

def defer (h : History) (i : Nat) (f : Frame) (refs : List Nat := []) : History :=
  record {h with holds := (f.subject :: h.holds).eraseDups} i refs "unresolved"

def start (h : History) (actor : String) (i : Nat) (f : Frame)
    (refs : List Nat := []) : History :=
  let state := if f.period == "past" then "past" else "current"
  let next : Slot := ⟨i,i,f.subject,actor,f.sign,f.version,state⟩
  if f.subject.isEmpty || !direction f.sign then defer h i f refs
  else record {h with slots := h.slots ++ [next]} i refs f.op

def adopts (q f : Frame) : Bool :=
  q.op == "quote" && q.voice == "quotation" && q.subject == f.subject &&
  q.sign == f.sign && q.version == f.version && f.voice == "self" && f.op == "adopt"

theorem quotation_needs_assent (q f : Frame) (h : f.op ≠ "adopt") :
    adopts q f = false := by simp [adopts,h]

def reassign (idx : Nat) (s : Slot) : Slot :=
  if s.latest + 1 == idx && live s then {s with state := "attributed", latest := idx} else s

theorem attribution_keeps_other_slots (idx : Nat) (s : Slot) (h : s.latest + 1 ≠ idx) :
    reassign idx s = s := by simp [reassign,h]

theorem attribution_never_adopts (idx : Nat) (s : Slot) (h : s.state ≠ "current") :
    (reassign idx s).state ≠ "current" := by unfold reassign; split <;> simp [h]

def afterCancellation (h : History) (f : Frame) (i : Nat) (actor : String) : History :=
  let selected := h.slots.filter fun s => s.state == "withdrawn" && s.latest + 1 == i && s.actor == actor
  match selected with
  | [s] =>
    if (f.subject.isEmpty || s.subject == f.subject) && (f.version == 0 || s.version == f.version) then
      start h actor i {f with subject := s.subject, version := s.version} [s.latest]
    else defer h i f
  | _ => defer h i f

def excludes (q f : Frame) : Bool :=
  q.op == "quote" && q.voice == "quotation" && q.subject == f.subject &&
  q.sign == "support" && f.sign == "exclude" && q.version == f.version &&
  f.voice == "self" && f.op == "exclude"

theorem exclusion_never_inverts_negative (q f : Frame) (negative : q.sign = "exclude") :
    excludes q f = false := by simp [excludes,negative]

def scopedTo (topic choice : Frame) : Bool :=
  topic.op == "topic" && choice.op == "scoped" && topic.version == choice.version &&
    (topic.subject.isEmpty || topic.subject == choice.subject)

theorem wrong_scope_not_used (topic choice : Frame)
    (named : topic.subject.isEmpty = false) (different : topic.subject ≠ choice.subject) :
    scopedTo topic choice = false := by simp [scopedTo, named, different]

theorem wrong_edition_not_used (topic choice : Frame)
    (different : topic.version ≠ choice.version) :
    scopedTo topic choice = false := by simp [scopedTo, different]

/-- A name is evidence only. A later choice must cite it, and the
    alternative requires two distinct descriptions for two distinct items. -/
def pairOfNames (u v : Frame) : Bool :=
  u.op == "name" && v.op == "name" && !u.subject.isEmpty && !v.subject.isEmpty &&
  u.subject != v.subject && u.label != v.label &&
  u.label.any (fun l => !l.isEmpty && u.exact.contains l && u.exact.contains u.subject) &&
  v.label.any (fun l => !l.isEmpty && v.exact.contains l && v.exact.contains v.subject) &&
  u.source == v.source && u.start == v.start && u.stop == v.stop &&
  u.period == "current" && v.period == "current" && u.version == v.version

theorem indistinct_names_fail (u v : Frame) (same : u.label = v.label) :
    pairOfNames u v = false := by simp [pairOfNames, same]

theorem same_referent_fails (u v : Frame) (same : u.subject = v.subject) :
    pairOfNames u v = false := by simp [pairOfNames, same]

def lookup (u v f : Frame) : Bool :=
  if f.op == "choose" then f.label == u.label && f.label.any (fun l => f.exact.contains l)
  else f.op == "other" && f.label == v.label

def viaName (actor : String) (prior : Option Frame) (h : History) (i : Nat) (f : Frame) : History :=
  match h.names with
  | [(a,x),(b,y)] =>
    let owned := prior.any fun p => p.op == "choose" && p.label == f.label && p.voice == "self" &&
      h.slots.any (fun s => s.original + 1 == i && s.actor == actor && s.state == "current")
    if !(pairOfNames x y) || f.period != "current" || (f.op == "other" && !owned) ||
        !(f.version == 0 || f.version == x.version) then defer h i f [a,b]
    else
      let picked := if lookup x y f then some (a,x) else if lookup y x f then some (b,y) else none
      match picked with
      | none => defer h i f [a,b]
      | some (n,target) =>
        let refs := if f.op == "other" then [a,b,i-1] else [n]
        if !f.subject.isEmpty && f.subject != target.subject then defer h i f refs
        else start h actor i {f with subject := target.subject, version := target.version} refs
  | _ => defer h i f

theorem alternatives_require_names (actor : String) (p : Option Frame) (h : History)
    (i : Nat) (f : Frame) (empty : h.names = []) :
    (viaName actor p h i f).slots = h.slots := by simp [viaName,empty,defer,record]

/-- Correcting *which* proposal is excluded changes two identified
    entries. Removing the old exclusion does not imply endorsement. -/
def retargetOne (i : Nat) (f : Frame) (old next s : Slot) : Slot :=
  if s.original == old.original then revise i {f with op := "cancel"} old s
  else revise i {f with op := "revise", sign := "exclude"} next s

theorem outside_pair_intact (i : Nat) (f : Frame) (x y s : Slot)
    (hx : s.original ≠ x.original) (hy : s.original ≠ y.original) :
    retargetOne i f x y s = s := by simp [retargetOne,hx,untouched i _ _ _ hy]

def retarget (h : History) (actor : String) (i : Nat) (f : Frame) : History :=
  let active := h.slots.filter fun s => s.actor == actor && s.state == "current" &&
    (f.version == 0 || s.version == f.version)
  let old := active.filter (fun s => s.sign == "exclude")
  let next := active.filter (fun s => s.sign == "support" && s.subject == f.subject)
  match old,next with
  | [a],[b] =>
    if a.subject != b.subject && a.version == b.version &&
       f.period == "current" && f.sign == "exclude" then
      record {h with slots := h.slots.map (retargetOne i f a b)} i [a.latest,b.latest] "retarget"
    else defer h i {f with subject := ""} [a.latest,b.latest]
  | _,_ => defer h i {f with subject := ""} (active.map (·.latest))

def step (xs : List Source) (actor : String) (older : Option Frame) (h : History)
    (i : Nat) (f : Frame) : History :=
  if !speaks xs actor f then record h i [] "attributed"
  else if f.op == "name" then record {h with names := h.names ++ [(i,f)]} i [] "name"
  else if f.op == "choose" || f.op == "other" then viaName actor older h i f
  else if f.op == "retarget" then retarget h actor i f
  else if f.op == "vote" then start h actor i f
  else if f.op == "reattribute" then
    if older.any (fun q => q.op == "vote" && speaks xs actor q) then
      record {h with slots := h.slots.map (reassign i)} i [i-1] "attributed"
    else defer h i f
  else if f.op == "adopt" then
    if older.any (fun q => adopts q f) then start h actor i f [i-1] else defer h i f
  else if f.op == "exclude" then
    if older.any (fun q => excludes q f) then start h actor i f [i-1] else defer h i f
  else if f.op == "scoped" then
    match h.topics with
    | [(n,topic)] =>
      let label := older.any fun q => q.voice == "outside" && q.subject == f.subject
      let refs := if topic.subject.isEmpty && label then [n,i-1] else [n]
      if scopedTo topic f && n < i then start h actor i f refs else defer h i f refs
    | _ => defer h i f
  else if f.op == "topic" then record {h with topics := h.topics ++ [(i,f)]} i [] "topic"
  else if f.op == "decide" then
    if older.any (fun q => q.op == "cancel" && speaks xs actor q) then afterCancellation h f i actor
    else if older.any (fun q =>
        q.subject == f.subject &&
        q.version == f.version && say xs q == actor &&
        ((q.op == "condition" && q.voice == "conditional") ||
          (q.op == "topic" && q.voice == "self") ||
          (q.op == "question" && q.voice == "question" && q.sign == f.sign) ||
          (q.op == "vote" && q.period == "past" && q.voice == "self" && (targets h actor q i).length == 1))) then
      start h actor i f [i-1] else defer h i f
  else if ["cancel","maintain","revise"].contains f.op then
    let found := targets h actor f i
    match found with
    | [s] =>
      if (f.op == "revise" && !direction f.sign) || f.period == "past" ||
         (f.op != "revise" && !f.sign.isEmpty && s.sign != f.sign) ||
         (f.ordinal == 0 && f.subject.isEmpty && !(older.any (speaks xs actor))) then
        defer h i f [s.latest]
      else record {h with slots := h.slots.map (revise i f s)} i [s.latest] f.op
    | _ => defer h i f (found.map (·.latest))
  else if f.op == "suspend" then
    let found := targets h actor f i
    let changed := h.slots.map fun s =>
      if matching actor f s then {s with state := "suspended",latest := i} else s
    record {h with slots := changed} i (found.map (·.latest)) "suspend"
  else if f.op == "hold" then defer h i f
  else record h i [] "outside"

theorem attributed_has_no_effect (xs : List Source) (actor : String) (older : Option Frame)
    (h : History) (i : Nat) (f : Frame) (foreign : speaks xs actor f = false) :
    (step xs actor older h i f).slots = h.slots ∧ (step xs actor older h i f).holds = h.holds := by
  simp [step,foreign,record]

def run (input : Input) : History :=
  let actor := (input.sources.getLast?.map Source.actor).getD "unknown"
  (input.frames.zipIdx.foldl (fun (h,prior) (f,i) =>
    (step input.sources actor prior h i f, some f)) (({} : History),none)).1

def relevant (h : History) (name : String) : List Slot :=
  h.slots.filter fun s => s.subject == name && s.state == "current"

def verdict (h : History) (name : String) : Option String :=
  if h.holds.contains "" || h.holds.contains name then none
  else match ((relevant h name).map Slot.sign).eraseDups with
    | [s] => some s
    | _ => none

theorem no_present_no_decision (h : History) (name : String) (missing : relevant h name = []) :
    verdict h name = none := by simp [verdict,missing]

theorem uncertainty_blocks (h : History) (name : String) (held : name ∈ h.holds) :
    verdict h name = none := by simp [verdict,held]

theorem verdict_has_evidence (h : History) (name sign : String)
    (found : verdict h name = some sign) : ∃ s ∈ relevant h name, s.sign = sign := by
  have member : sign ∈ ((relevant h name).map Slot.sign).eraseDups := by
    unfold verdict at found
    split at found
    · contradiction
    · split at found
      · rename_i value eq
        simp_all
      · contradiction
  simpa using member

theorem verdict_has_current_support (h : History) (name sign : String)
    (found : verdict h name = some sign) :
    ∃ s ∈ h.slots, s.subject = name ∧ s.state = "current" ∧ s.sign = sign := by
  obtain ⟨s,mem,valid⟩ := verdict_has_evidence h name sign found
  simp [relevant] at mem
  exact ⟨s,mem.1,mem.2.1,mem.2.2,valid⟩

def evaluate (x : Input) : Json :=
  let ordered := x.frames.zipIdx.all fun (f,i) =>
    i == 0 || x.frames[i-1]?.any fun prev =>
      prev.source < f.source || (prev.source == f.source && prev.start ≤ f.start)
  let checked := ordered && x.frames.all (soundSpan x.sources)
  let h := run x
  let decisions := x.subjects.map fun name =>
    let sign := if checked then verdict h name else none
    Json.mkObj [("subject",toJson name),("sign",toJson sign)]
  Json.mkObj [("consistent",toJson checked),("decisions",toJson decisions),
    ("links",toJson h.links),("slots",toJson h.slots),("held",toJson h.holds)]

def batch (items : List Input) : Json :=
  Json.mkObj [("reviews",toJson (items.map evaluate))]

end Discourse
