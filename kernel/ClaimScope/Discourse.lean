import Std
import Lean.Data.Json
import ClaimScope.Timeline
import WorkVocabulary.Decisions

/- Resolve a *proposed parse*, not a speaker's identity or an authorization.
   A slot refers to the original decision, even after withdrawal or revision.
   Frames and links are retained so that every transition can be inspected. -/
namespace Discourse
open Lean
open WorkVocabulary (Review ReviewIssue Stance Verdict Coverage)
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
  target_kind : Option String
  reported_by : Option Timeline.Segment
  deriving FromJson

structure Input where
  sources : List Source
  frames : List Frame
  subjects : List String
  -- Previous clients omit this field. Derived FromJson requires Bool
  -- fields even when the structure constructor declares a default.
  through_end : Option Bool
  deriving FromJson

structure Slot where
  original : Nat
  latest : Nat
  subject : String
  actor : String
  sign : String
  version : Nat
  state : String
  target_kind : String
  purpose : Option String
  deriving ToJson, Repr, DecidableEq

structure Edge where
  atFrame : Nat
  basis : List Nat
  effect : String
  deriving ToJson

/-- Local to a single proposed reading and speaker. Zero stays unspecified.
    A label is insufficient to construct a WorkVocabulary.Matter, and a
    source actor string is insufficient to construct an authorized Review. -/
structure CandidateMatter where
  subject : String
  version : Nat
  target_kind : String
  purpose : Option String
  deriving DecidableEq, ToJson

def Slot.key (s : Slot) : CandidateMatter := ⟨s.subject, s.version, s.target_kind, s.purpose⟩

def Frame.key (f : Frame) : CandidateMatter :=
  -- A name such as 青い札 is an alias, not a purpose.
  let purpose := if ["choose","other","name"].contains f.op then none else f.label
  ⟨f.subject, f.version, f.target_kind.getD "proposal", purpose⟩

structure Problem where
  atFrame : Nat
  affected : List CandidateMatter
  findings : List ReviewIssue

structure History where
  slots : List Slot := []
  links : List Edge := []
  problems : List Problem := []
  topics : List (Nat × Frame) := []
  names : List (Nat × Frame) := []

def History.holds (h : History) : List String :=
  (h.problems.flatMap fun p => p.affected.map (·.subject)).eraseDups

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

def live (s : Slot) := s.state == "current" || s.state == "past" || s.state == "suspended"

def describes (f : Frame) (s : Slot) : Bool :=
  (f.subject.isEmpty || (f.subject == s.subject && f.key.target_kind == s.target_kind)) &&
    (f.version == 0 || f.version == s.version) && (f.key.purpose.isNone || f.key.purpose == s.purpose)

def matching (actor : String) (f : Frame) (s : Slot) : Bool :=
  s.actor == actor && live s && describes f s

/-- Ordinals never count quoted or merely proposed choices. Location is
    resolved before matching the name, and never renumbered by retirement. -/
def numbered (h : History) (actor : String) (ordinal : Nat) : List Slot :=
  let choices := h.slots.filter (fun s => s.actor == actor && s.state != "attributed")
  if ordinal == 0 then [] else choices[ordinal - 1]?.toList

def targets (h : History) (actor : String) (f : Frame) (idx : Nat) : List Slot :=
  let xs := if f.ordinal == 0 then h.slots else numbered h actor f.ordinal
  xs.filter fun s => matching actor f s && (!f.immediate || s.latest + 1 == idx)

def revise (frame : Nat) (f : Frame) (picked : Slot) (s : Slot) : Slot :=
  if s.original != picked.original || !live s then s
  else if f.op == "cancel" then {s with latest := frame, state := "withdrawn"}
  else if f.op == "maintain" then {s with latest := frame, state := "current"}
  else if f.op == "revise" && f.sign == "hold" then
    {s with latest := frame, state := "suspended", sign := ""}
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
  simp [matching,describes,hv,h]

theorem no_other_speaker (actor : String) (f : Frame) (s : Slot)
    (h : s.actor ≠ actor) : matching actor f s = false := by simp [matching,h]

def record (h : History) (i : Nat) (refs : List Nat) (why : String) : History :=
  {h with links := h.links ++ [⟨i,refs,why⟩]}

def dispute (h : History) (i : Nat) (refs : List Nat) (affected : List CandidateMatter)
    (findings : List ReviewIssue) : History :=
  record {h with problems := h.problems ++ [⟨i,affected,findings⟩]} i refs "unresolved"

def defer (h : History) (i : Nat) (f : Frame) (refs : List Nat := []) : History :=
  let known := h.slots.filter (fun s => s.state != "attributed" && describes f s)
  let affected := if f.subject.isEmpty || known.isEmpty then [f.key] else (known.map Slot.key).eraseDups
  dispute h i refs affected []

/-- Keep the ordinal's original occurrence, even when the description
    identifies another decision or the numbered one has been withdrawn. -/
def change (h : History) (actor : String) (i : Nat) (f : Frame)
    (previousIsSelf : Bool) : History :=
  -- For a withdrawal, 採用 / 不採用 describes the prior stance. For a
  -- correction it describes the replacement. An ordinal is never filtered
  -- by stance, so a wrong sign cannot move the operation to another vote.
  let named := h.slots.filter fun s => matching actor f s && (!f.immediate || s.latest + 1 == i) &&
    (f.op != "cancel" || f.sign.isEmpty || f.sign == s.sign)
  let linked := if f.ordinal == 0 then named else numbered h actor f.ordinal
  let findings := Review.priorIssues true linked (describes f) (linked.any fun s => !live s)
  if !findings.isEmpty then
    let useDescription := linked.isEmpty || findings.contains .differentMatter
    let extra := if f.subject.isEmpty || !useDescription then [] else named
    let described := if !extra.isEmpty then extra.map Slot.key
      else if !useDescription then []
      else if !f.subject.isEmpty || linked.isEmpty then [f.key]
      else if f.version != 0 || f.key.purpose.isSome then
        linked.map fun s => {s.key with
          version := if f.version == 0 then s.version else f.version
          purpose := f.key.purpose <|> s.purpose}
      else []
    let affected := Review.affectedBy findings described (linked.map Slot.key)
    dispute h i ((linked ++ extra).map Slot.latest).eraseDups affected findings
  else match linked with
  | [s] =>
    if (f.op == "revise" && !direction f.sign && f.sign != "hold") || f.period == "past" ||
        (f.op == "maintain" && s.state == "suspended") ||
        (f.op != "revise" && !f.sign.isEmpty && s.sign != f.sign) ||
        (f.immediate && s.latest + 1 != i) ||
        (f.ordinal == 0 && f.subject.isEmpty && !previousIsSelf) then
      dispute h i [s.latest] [s.key] []
    else record {h with slots := h.slots.map (revise i f s)} i [s.latest] f.op
  | _ => defer h i f (linked.map (·.latest))

def start (h : History) (actor : String) (i : Nat) (f : Frame)
    (refs : List Nat := []) : History :=
  let state := if f.period == "past" then "past" else "current"
  let next : Slot := ⟨i,i,f.subject,actor,f.sign,f.version,state,f.key.target_kind,f.key.purpose⟩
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
    if describes f s then
      let revised := {f with
        subject := s.subject, version := s.version
        target_kind := some s.target_kind, label := s.purpose}
      start h actor i revised [s.latest]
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
    (viaName actor p h i f).slots = h.slots := by simp [viaName,empty,defer,dispute,record]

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
    if a.subject != b.subject && a.version == b.version && a.purpose == b.purpose &&
       a.target_kind == f.key.target_kind && b.target_kind == f.key.target_kind &&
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
    if older.any (fun q => (q.op == "vote" || q.op == "suspend") && speaks xs actor q) then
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
    change h actor i f (older.any (speaks xs actor))
  else if f.op == "suspend" then
    -- A fresh hold is a judgment of its own. Only an explicit correction
    -- retires a prior stance while keeping its original ordinal.
    if f.subject.isEmpty || f.period == "past" then defer h i f
    else
      let pending : Slot := ⟨i,i,f.subject,actor,"",f.version,"suspended",f.key.target_kind,f.key.purpose⟩
      record {h with slots := h.slots ++ [pending]} i [] "suspend"
  else if f.op == "hold" then defer h i f
  else record h i [] "outside"

theorem attributed_has_no_effect (xs : List Source) (actor : String) (older : Option Frame)
    (h : History) (i : Nat) (f : Frame) (foreign : speaks xs actor f = false) :
    (step xs actor older h i f).slots = h.slots ∧ (step xs actor older h i f).holds = h.holds := by
  simp [step,foreign,record,History.holds]

def run (input : Input) : History :=
  let actor := (input.sources.getLast?.map Source.actor).getD "unknown"
  (input.frames.zipIdx.foldl (fun (h,prior) (f,i) =>
    (step input.sources actor prior h i f, some f)) (({} : History),none)).1

def relevant (h : History) (name : String) : List Slot :=
  h.slots.filter fun s => s.subject == name && s.state == "current" &&
    s.target_kind == "proposal" && s.purpose.isNone

/-- The legacy projection omits versions. Never choose one of several
    directions, or project a held or incomplete reading as a vote. -/
def verdict (h : History) (name : String) : Option String :=
  let signs := (relevant h name).map Slot.sign
  let result := Review.resolve .throughEnd (h.holds.contains "" || h.holds.contains name) fun
    | .accept => signs.contains "support"
    | .reject => signs.contains "exclude"
    | .hold => h.slots.any fun s => s.subject == name && s.state == "suspended" &&
        s.target_kind == "proposal" && s.purpose.isNone
  match result with
  | .accepted => some "support"
  | .rejected => some "exclude"
  | _ => none

theorem uncertainty_blocks (h : History) (name : String) (held : name ∈ h.holds) :
    verdict h name = none := by simp [verdict,Review.resolve,held]

theorem verdict_has_evidence (h : History) (name sign : String)
    (found : verdict h name = some sign) : ∃ s ∈ relevant h name, s.sign = sign := by
  have member : sign ∈ (relevant h name).map Slot.sign := by
    simp only [verdict, Review.resolve, List.contains_iff_mem] at found
    grind
  simpa using member

theorem no_present_no_decision (h : History) (name : String) (missing : relevant h name = []) :
    verdict h name = none := by
  cases eq : verdict h name with
  | none => rfl
  | some sign =>
    obtain ⟨s,mem,_⟩ := verdict_has_evidence h name sign eq
    simp [missing] at mem

theorem verdict_has_current_support (h : History) (name sign : String)
    (found : verdict h name = some sign) :
    ∃ s ∈ h.slots, s.subject = name ∧ s.state = "current" ∧ s.sign = sign := by
  obtain ⟨s,mem,valid⟩ := verdict_has_evidence h name sign found
  simp [relevant] at mem
  obtain ⟨member,⟨⟨subject,current⟩,_⟩,_⟩ := mem
  exact ⟨s,member,subject,current,valid⟩

def issueName : ReviewIssue → String
  | .differentMatter => "differentMatter"
  | .missingPrior => "missingPrior"
  | .inactivePrior => "inactivePrior"
  | .ambiguousPrior => "ambiguousPrior"
  | .duplicateId => "duplicateId"
  | .outOfOrder => "outOfOrder"
  | .notDirect => "notDirect"
  | .notOwner => "notOwner"
  | .differentWork => "differentWork"
  | .sourceCollision => "sourceCollision"

def verdictName : Verdict → String
  | .accepted => "accepted"
  | .rejected => "rejected"
  | .held => "held"
  | .conflict => "conflict"
  | .unknown => "unknown"
  | .unconfirmed => "unconfirmed"

def Slot.position (s : Slot) : Option Stance :=
  if s.state == "suspended" then some .hold
  else if s.state != "current" then none
  else if s.sign == "support" then some .accept
  else if s.sign == "exclude" then some .reject
  else none

structure Assessment where
  key : CandidateMatter
  verdict : Verdict
  reasons : List String
  basis : List Nat

def Assessment.json (a : Assessment) : Json :=
  Json.mkObj [("subject",toJson a.key.subject), ("version",toJson a.key.version),
    ("target_kind",toJson a.key.target_kind), ("purpose",toJson a.key.purpose),
    ("verdict",toJson (verdictName a.verdict)), ("reasons",toJson a.reasons), ("basis",toJson a.basis)]

def Problem.applies (p : Problem) (key : CandidateMatter) : Bool :=
  p.affected.any fun k => k.subject.isEmpty || k == key

def assess (h : History) (coverage : Coverage) (key : CandidateMatter) : Assessment :=
  let slots := h.slots.filter fun s => s.key == key && s.state != "attributed"
  let current := slots.filter fun s => s.position.isSome
  let problems := h.problems.filter (·.applies key)
  let has := fun (stance : Stance) => current.any fun s => s.position == some stance
  let result := Review.resolve coverage (!problems.isEmpty) has
  let reasons := problems.flatMap fun p =>
    if p.findings.isEmpty then ["unresolved"] else p.findings.map issueName
  let reasons := reasons ++ (if coverage == .partialHistory then ["partial_history"] else []) ++
    (if has .hold then ["explicit_hold"] else []) ++
    (if has .accept && has .reject then ["conflict"] else []) ++
    (if current.isEmpty && problems.isEmpty && slots.any (·.state == "withdrawn")
      then ["withdrawn"] else [])
  let basis := (if current.isEmpty then slots else current).map Slot.latest ++ problems.map Problem.atFrame
  ⟨key, result, reasons.eraseDups, basis.eraseDups⟩

def assessAll (h : History) (coverage : Coverage) (names : List String) : List Assessment :=
  let known := (h.slots.map Slot.key ++ (h.problems.flatMap Problem.affected)).filter
    (fun k => !k.subject.isEmpty)
  let unseen := names.filter (fun name => !known.any (·.subject == name))
  (known ++ unseen.map (fun name => CandidateMatter.mk name 0 "proposal" none)).eraseDups.map
    (assess h coverage)

def evaluate (x : Input) : Json :=
  let ordered := x.frames.zipIdx.all fun (f,i) =>
    i == 0 || x.frames[i-1]?.any fun prev =>
      prev.source < f.source || (prev.source == f.source && prev.start ≤ f.start)
  let checked := ordered && x.frames.all (soundSpan x.sources)
  let h := run x
  let throughEnd := x.through_end.getD true
  let coverage : Coverage := if checked && throughEnd then .throughEnd else .partialHistory
  let results := assessAll h coverage x.subjects
  let decisions := x.subjects.map fun name =>
    let sign := if coverage == .throughEnd then verdict h name else none
    Json.mkObj [("subject",toJson name),("sign",toJson sign)]
  Json.mkObj [("consistent",toJson checked),("decisions",toJson decisions),
    ("assessments",toJson (results.map Assessment.json)),("through_end",toJson throughEnd),
    ("links",toJson h.links),("slots",toJson h.slots),("held",toJson h.holds)]

def batch (items : List Input) : Json :=
  Json.mkObj [("reviews",toJson (items.map evaluate))]

end Discourse
