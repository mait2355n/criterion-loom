import WorkVocabulary.Origin

/-!
採否は案・定義・文案・制作物のいずれかの特定版に対する判断。
撤回と訂正は過去の判断を指す操作。確定した発言の時系列だけを再生し、
作用先の食い違いを履歴から消さない。現実世界の権限は判定しない。
-/
namespace WorkVocabulary
set_option autoImplicit false

inductive Target where
  | proposal (item : Edition .proposal)
  | definition (item : Concept)
  | wording (item : Edition .claim)
  | delivery (item : Work)
  deriving Repr, DecidableEq

structure Matter where
  context : Context
  target : Target
  deriving Repr, DecidableEq

inductive Stance where
  | accept | reject | hold
  deriving Repr, DecidableEq

inductive DecisionAct where
  | judge (choice : Stance)
  | withdraw (prior : Id .decision)
  | correct (prior : Id .decision) (choice : Stance)
  deriving Repr, DecidableEq

/-- 新しい判断を表す場合だけ向きを持つ。撤回には向きがない。 -/
def DecisionAct.position : DecisionAct → Option Stance
  | .judge s | .correct _ s => some s
  | .withdraw _ => none

def DecisionAct.priorId : DecisionAct → Option (Id .decision)
  | .judge _ => none
  | .withdraw p | .correct p _ => some p

structure DecisionEvent where
  id : Id .decision
  matter : Matter
  author : Actor
  origin : Provenance
  time : Nat
  act : DecisionAct
  deriving Repr, DecidableEq

inductive ReviewIssue where
  | duplicateId | outOfOrder | notDirect | notOwner
  | missingPrior | inactivePrior | differentMatter | differentWork | sourceCollision | ambiguousPrior
  deriving Repr, DecidableEq

/-- 失敗した申告もその根拠を含めて保持する。 -/
structure Receipt where
  event : DecisionEvent
  issue : Option ReviewIssue
  affected : List Matter
  findings : List ReviewIssue
  deriving Repr

inductive Verdict where
  | accepted | rejected | held | conflict | unknown | unconfirmed
  deriving Repr, DecidableEq

/-- 履歴の途中で判断主体を取り替えられないよう、本人を型に持たせる。 -/
structure Review (owner : Actor) where
  private mk ::
  trail : List Receipt := []
  live : List DecisionEvent := []
  deriving Repr

namespace Review

/-- 誰の発言をこの判断列で使えるか。 -/
def authorized (owner : Actor) (e : DecisionEvent) : Prop :=
  owner.kind = .person ∧ e.author = owner ∧ e.origin.directBy owner = true

instance (owner : Actor) (e : DecisionEvent) : Decidable (authorized owner e) := by
  unfold authorized
  infer_instance

/-- Resolve the reference before comparing its description. This part of the
    check also applies to a proposed reading without an authenticated owner. -/
def priorIssues {α : Type} (requested : Bool) (linked : List α)
    (sameMatter : α → Bool) (inactive : Bool) : List ReviewIssue :=
  (if requested && linked.isEmpty then [.missingPrior] else []) ++
  (if linked.length > 1 then [.ambiguousPrior] else []) ++
  (if linked.any (fun x => !sameMatter x) then [.differentMatter] else []) ++
  (if inactive then [.inactivePrior] else [])

/-- A disputed reference implicates both descriptions, even when they disagree. -/
def affectedBy {α : Type} [DecidableEq α] (issues : List ReviewIssue)
    (described linked : List α) : List α :=
  if issues.isEmpty then [] else (described ++ linked).eraseDups

/-- 同じ行の複数の不備を調べ、先に見つけた不備で残りの作用先を隠さない。 -/
def diagnose (owner : Actor) (r : Review owner) (e : DecisionEvent) : List ReviewIssue × List Matter :=
  if authorized owner e then
    let history := r.trail.filter fun x => decide (authorized owner x.event)
    let duplicates := history.filter fun x => decide (x.event.id = e.id)
    let linked := history.filter fun x => decide (e.act.priorId = some x.event.id)
    let source := e.origin.passage.source
    let clashes := history.filter fun x =>
      let other := x.event.origin.passage.source
      decide (other.edition = source.edition ∧ other ≠ source)
    let work := match e.matter.target with
      | .delivery w => decide (e.matter.context.work ≠ w)
      | _ => false
    let expired := match e.act.priorId with
      | some ref => !linked.isEmpty && !r.live.any fun t => decide (t.id = ref)
      | none => false
    let found : List ReviewIssue :=
      (if work then [.differentWork] else []) ++
      (if !duplicates.isEmpty then [.duplicateId] else []) ++
      (if !clashes.isEmpty then [.sourceCollision] else []) ++
      (if history.any (fun x => decide (x.event.time > e.time)) then [.outOfOrder] else []) ++
      priorIssues e.act.priorId.isSome linked (fun x => decide (x.event.matter = e.matter)) expired
    ⟨found, affectedBy found [e.matter] ((duplicates ++ linked ++ clashes).map (·.event.matter))⟩
  else if owner.kind = .person ∧ e.author = owner then ⟨[.notDirect], []⟩
  else ⟨[.notOwner], []⟩

/-- 短い表示には代表一件を返す。全件は Receipt.findings に残す。 -/
def check (owner : Actor) (r : Review owner) (e : DecisionEvent) : Option ReviewIssue × List Matter :=
  let (found,affected) := r.diagnose owner e
  ⟨found.head?,affected⟩

theorem check_authorized (owner : Actor) (r : Review owner) (e : DecisionEvent)
    (ok : (r.check owner e).1 = none) : authorized owner e := by
  simp only [check,diagnose] at ok
  split at ok
  · assumption
  · split at ok <;> contradiction

/-- 訂正も新しい番号で残す。現在の一覧を変えても履歴は残す。 -/
def advance (xs : List DecisionEvent) (e : DecisionEvent) : List DecisionEvent :=
  match e.act with
  | .judge _ => e :: xs
  | .withdraw p => xs.filter fun prior => decide (prior.id ≠ p)
  | .correct p _ => e :: xs.filter fun prior => decide (prior.id ≠ p)

def step (owner : Actor) (r : Review owner) (e : DecisionEvent) : Review owner :=
  let (issue,affected) := r.check owner e
  let recpt : Receipt := ⟨e,issue,affected,(r.diagnose owner e).1⟩
  ⟨r.trail ++ [recpt], if recpt.issue.isSome then r.live else advance r.live e⟩

def replay (owner : Actor) (events : List DecisionEvent) : Review owner :=
  events.foldl (step owner) {}

/-- 指定時点までの発言に限った照合。末尾を確認したかは別に申告する。 -/
def asOf (owner : Actor) (events : List DecisionEvent) (t : Nat) : Review owner :=
  replay owner (events.filter fun e => decide (e.time ≤ t))

def issues {owner : Actor} (r : Review owner) (m : Matter) : List Receipt :=
  r.trail.filter fun x => decide (m ∈ x.affected)

def effective {owner : Actor} (r : Review owner) (m : Matter) : List DecisionEvent :=
  r.live.filter fun e => decide (e.matter = m)

def records (xs : List DecisionEvent) (s : Stance) : Bool :=
  xs.any fun e => decide (e.act.position = some s)

/-- Shared policy for one matter. The caller supplies the scope of the
    history and the evidence for each stance, never a default identity. -/
def resolve (coverage : Coverage) (disputed : Bool) (has : Stance → Bool) : Verdict :=
  if coverage = .partialHistory then .unconfirmed
  else if disputed then .held
  else if has .accept && has .reject then .conflict
  else if has .hold then .held
  else if has .accept then .accepted
  else if has .reject then .rejected
  else .unknown

/-- 両方向の判断があれば対立と表示し、保留を含む行は effective にすべて残す。 -/
def verdict {owner : Actor} (r : Review owner) (coverage : Coverage) (m : Matter) : Verdict :=
  resolve coverage (!(r.issues m).isEmpty) (records (r.effective m))

theorem incomplete {owner : Actor} (r : Review owner) (m : Matter) :
    r.verdict .partialHistory m = .unconfirmed := by simp [verdict,resolve]

theorem step_appends (owner : Actor) (r : Review owner) (e : DecisionEvent) :
    (step owner r e).trail.map (·.event) = r.trail.map (·.event) ++ [e] := by
  simp [step]

theorem fold_preserves (owner : Actor) (start : Review owner) (events : List DecisionEvent) :
    (events.foldl (step owner) start).trail.map (·.event) =
      start.trail.map (·.event) ++ events := by
  induction events generalizing start with
  | nil => simp
  | cons a xs ih =>
    simp only [List.foldl_cons, ih, step_appends, List.append_assoc, List.singleton_append]

theorem replay_preserves (owner : Actor) (events : List DecisionEvent) :
    (replay owner events).trail.map (·.event) = events := by
  simp [replay,fold_preserves]

/-- 操作が不成立でも根拠は上の履歴に残る。 -/
theorem refused_keeps_live (owner : Actor) (r : Review owner) (e : DecisionEvent)
    (h : (r.check owner e).1 ≠ none) :
    (step owner r e).live = r.live := by
  simp [step, Option.isSome_iff_ne_none, h]

/-- 撤回後も有効な判断は、操作前から存在した判断だけ。 -/
theorem withdrawal_subset (owner : Actor) (r : Review owner) (e row : DecisionEvent)
    (p : Id .decision) (h : e.act = .withdraw p)
    (mem : row ∈ (step owner r e).live) : row ∈ r.live := by
  simp only [step, advance, h] at mem
  split at mem
  · exact mem
  · exact (List.mem_filter.mp mem).1

theorem withdrawal_keeps_other (owner : Actor) (r : Review owner) (e row : DecisionEvent)
    (p : Id .decision) (action : e.act = .withdraw p)
    (other : row.id ≠ p) (h : row ∈ r.live) : row ∈ (step owner r e).live := by
  simp only [step, advance, action]
  split <;> simp [other,h]

theorem withdrawal_retires (owner : Actor) (r : Review owner) (e row : DecisionEvent)
    (p : Id .decision) (action : e.act = .withdraw p)
    (ok : (r.check owner e).1 = none) (same : row.id = p) :
    row ∉ (step owner r e).live := by
  simp [step,advance,action,ok,same]

theorem records_iff (xs : List DecisionEvent) (s : Stance) :
    records xs s = true ↔ ∃ e ∈ xs, e.act.position = some s := by
  simp [records]

theorem rejected_has_basis {owner : Actor} (r : Review owner) (c : Coverage) (m : Matter)
    (h : r.verdict c m = .rejected) :
    ∃ e ∈ r.live, e.matter = m ∧ e.act.position = some .reject := by
  have present : records (r.effective m) .reject = true := by
    unfold verdict resolve at h
    split at h <;> try contradiction
    repeat' first | contradiction | split at h
    assumption
  obtain ⟨e,hm,ha⟩ := (records_iff _ _).mp present
  simp only [effective, List.mem_filter, decide_eq_true_eq] at hm
  exact ⟨e,hm.1,hm.2,ha⟩

theorem accepted_has_basis {owner : Actor} (r : Review owner) (c : Coverage) (m : Matter)
    (h : r.verdict c m = .accepted) :
    ∃ e ∈ r.live, e.matter = m ∧ e.act.position = some .accept := by
  have present : records (r.effective m) .accept = true := by
    unfold verdict resolve at h
    repeat' first | contradiction | split at h
    assumption
  obtain ⟨e,hm,ha⟩ := (records_iff _ _).mp present
  simp only [effective, List.mem_filter, decide_eq_true_eq] at hm
  exact ⟨e,hm.1,hm.2,ha⟩

/-- 採用の撤回に続いて不採用になるなら、独立した不採用判断が先にあった。 -/
theorem withdrawal_cannot_invent_rejection (owner : Actor) (r : Review owner) (e : DecisionEvent)
    (p : Id .decision) (h : e.act = .withdraw p) (c : Coverage) (m : Matter)
    (result : (step owner r e).verdict c m = .rejected) :
    ∃ original ∈ r.live, original.matter = m ∧ original.act.position = some .reject := by
  obtain ⟨prior,member,rest⟩ := rejected_has_basis _ _ _ result
  exact ⟨prior,withdrawal_subset owner r e prior p h member,rest⟩

/-- 対立の解消で既存の採用だけが残る場合はある。撤回自体が採用を与えることはない。 -/
theorem withdrawal_cannot_invent_acceptance (owner : Actor) (r : Review owner) (e : DecisionEvent)
    (p : Id .decision) (h : e.act = .withdraw p) (c : Coverage) (m : Matter)
    (result : (step owner r e).verdict c m = .accepted) :
    ∃ original ∈ r.live, original.matter = m ∧ original.act.position = some .accept := by
  obtain ⟨prior,member,rest⟩ := accepted_has_basis _ _ _ result
  exact ⟨prior,withdrawal_subset owner r e prior p h member,rest⟩


theorem advance_member (xs : List DecisionEvent) (e row : DecisionEvent)
    (h : row ∈ advance xs e) : row = e ∨ row ∈ xs := by
  unfold advance at h
  split at h <;> simp only [List.mem_cons, List.mem_filter] at h <;> grind

/-- 有効な判断には、元の列に直接記録された本人の判断がある。 -/
theorem replay_authorized (owner : Actor) (events : List DecisionEvent)
    (row : DecisionEvent) (h : row ∈ (replay owner events).live) :
    row ∈ events ∧ authorized owner row := by
  suffices aux : ∀ (es : List DecisionEvent) (s : Review owner),
      row ∈ (es.foldl (step owner) s).live →
      row ∈ s.live ∨ (row ∈ es ∧ authorized owner row) by
    simpa using aux events {} h
  intro es
  induction es with
  | nil => simp
  | cons e es ih =>
    intro s member
    rcases ih (step owner s e) member with present | ⟨later, auth⟩
    · by_cases ok : (s.check owner e).1 = none
      · simp only [step,ok,Option.isSome_none, Bool.false_eq_true, ite_false] at present
        rcases advance_member _ _ _ present with rfl | old
        · exact .inr ⟨List.mem_cons_self,check_authorized _ _ _ ok⟩
        · exact .inl old
      · rw [refused_keeps_live owner s e ok] at present
        exact .inl present
    · exact .inr ⟨List.mem_cons_of_mem _ later,auth⟩


theorem problems_hold {owner : Actor} (r : Review owner) (m : Matter) (x : Receipt)
    (hx : x ∈ r.trail) (affected : m ∈ x.affected) :
    r.verdict .throughEnd m = .held := by
  have hm : x ∈ r.issues m := List.mem_filter.mpr ⟨hx, decide_eq_true affected⟩
  have notEmpty : (r.issues m).isEmpty = false := by
    cases h : r.issues m with
    | nil => simp [h] at hm
    | cons => rfl
  simp [verdict,resolve,notEmpty]

theorem accepted_is_direct (owner : Actor) (events : List DecisionEvent) (c : Coverage) (m : Matter)
    (h : (replay owner events).verdict c m = .accepted) :
    ∃ e ∈ events, authorized owner e ∧ e.matter = m ∧ e.act.position = some .accept := by
  obtain ⟨e,active,what,how⟩ := accepted_has_basis _ _ _ h
  obtain ⟨fromList,auth⟩ := replay_authorized _ _ _ active
  exact ⟨e,fromList,auth,what,how⟩

end Review

/-- 定義の採否はその概念の版と文脈に結びつける。時点外なら照会自体が範囲外。 -/
def Definition.reviewAt {α : Type} (d : Definition α) (q : Query) (owner : Actor)
    (events : List DecisionEvent) (c : Coverage) : Option Verdict :=
  if d.scope.applies q then
    some ((Review.asOf owner events q.time).verdict c ⟨q.context, .definition d.concept⟩)
  else none

theorem Definition.incomplete_never_accepted {α : Type} (d : Definition α)
    (q : Query) (owner : Actor) (events : List DecisionEvent) :
    d.reviewAt q owner events .partialHistory ≠ some .accepted := by
  unfold reviewAt
  split <;> simp [Review.incomplete]

end WorkVocabulary
