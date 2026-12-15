import WorkVocabulary.Decisions
import WorkVocabulary.Reasoning

/-!
目的・要求・仕様・設計の対応、実施を許す範囲、実施記録と検査を別々に示す。
いずれの記録も実際の操作を実行しない。
-/
namespace WorkVocabulary
set_option autoImplicit false
variable {α : Type}

/-- 用途を限定した記述。別の役割の記述をそのまま渡すことはできない。 -/
abbrev Statement (α : Type) (role : Role) := { c : Claim α // c.role = role }
abbrev Objective (α : Type) := Statement α .objective
abbrev Question (α : Type) := Statement α .question
abbrev Request (α : Type) := Statement α .request
abbrev Design (α : Type) := Statement α .design

/-- ある仕様とその判定基準。仕様の文章と検査条件の対応を示す根拠を残す。 -/
structure Specification (α : Type) where
  words : Statement α .specification
  criterion : Criterion α
  basis : Provenance
  sameContext : words.val.scope.context = criterion.scope.context

/-- ある目的に対する案。目的と提案者は原文の来歴から独立に辿れる。 -/
structure Proposal (α : Type) where
  edition : Edition .proposal
  aim : Objective α
  idea : Statement α .proposal
  sameContext : aim.val.scope.context = idea.val.scope.context

def Proposal.matter (p : Proposal α) : Matter :=
  ⟨p.idea.val.scope.context, .proposal p.edition⟩

/-- 比較中の別案。どちらを採るかはここに含めない。 -/
structure Alternatives (α : Type) where
  left : Proposal α
  right : Proposal α
  sharedAim : left.aim = right.aim
  different : left.edition ≠ right.edition

/-- 要求をどの仕様で確かめ、どの設計で満たそうとするか。対応の根拠と実際の達成は別。 -/
structure Trace (α : Type) where
  request : Request α
  specification : Specification α
  design : Design α
  rationale : Provenance
  relates : request.val.scope.context = specification.criterion.scope.context
  plans : design.val.scope.context = specification.criterion.scope.context

def Trace.applies (t : Trace α) (q : Query) : Bool :=
  t.request.val.scope.applies q && t.specification.words.val.scope.applies q &&
  t.specification.criterion.scope.applies q && t.design.val.scope.applies q

/-- いつ、誰が、どの対象に、どの操作をするか。時点と制作物は query が持つ。 -/
structure Action where
  agent : Actor
  verb : Id .action
  object : Entity
  query : Query
  deriving Repr, DecidableEq

/-- 指定された許可者による個別の許可。対象の版、相手、操作と有効範囲を限定する。 -/
structure Grant where
  issuer : Actor
  recipient : Actor
  verb : Id .action
  object : Entity
  scope : Scope
  origin : Provenance
  deriving Repr, DecidableEq

/-- 与えられた許可の一致検査。許可が今も有効か、許可者の権限があるかは入力側で確認する。 -/
def Grant.matchesAction (g : Grant) (issuer : Actor) (a : Action) : Bool :=
  decide (issuer.kind = .person ∧ g.issuer = issuer ∧ g.origin.directBy issuer = true ∧
    g.recipient = a.agent ∧ g.verb = a.verb ∧ g.object = a.object ∧ g.scope.applies a.query = true)

theorem Grant.exact (g : Grant) (issuer : Actor) (a : Action) (ok : g.matchesAction issuer a = true) :
    g.recipient = a.agent ∧ g.verb = a.verb ∧ g.object = a.object ∧ g.scope.applies a.query = true :=
  (of_decide_eq_true ok).2.2.2

theorem Grant.no_transfer (g : Grant) (issuer : Actor) (a : Action) (other : g.object ≠ a.object) :
    g.matchesAction issuer a = false := by simp [matchesAction,other]

/-- 作業が読み書きする版と前提を明示する。入力一覧から自動で全依存を推定しない。 -/
structure Task (α : Type) where
  edition : Edition .task
  action : Action
  inputs : List Entity
  output : Entity
  prerequisite : Criterion α
  here : prerequisite.scope.applies action.query = true

def Task.dependsOn (t : Task α) : List Entity :=
  t.inputs ++ t.prerequisite.test.atoms.map (·.subject)

def Task.feeds (first second : Task α) : Prop := first.output ∈ second.dependsOn

theorem Task.prerequisite_dependency (t : Task α) (k : Atom α)
    (mem : k ∈ t.prerequisite.test.atoms) : k.subject ∈ t.dependsOn := by
  exact List.mem_append_right _ (List.mem_map.mpr ⟨k,mem,rfl⟩)

/-- 作業の対象時点で前提が揃い、指定の許可が照合できたという限定した判定。 -/
def Task.ready [DecidableEq α] (t : Task α) (f : Frame α) (issuer : Actor)
    (active : List Grant) : Bool :=
  decide (t.action.query = f.query ∧ t.prerequisite.evaluate f = some .met)
    && active.any (fun g => g.matchesAction issuer t.action)

theorem Task.ready_requires_grant [DecidableEq α] (t : Task α) (f : Frame α)
    (issuer : Actor) (gs : List Grant) (h : t.ready f issuer gs = true) :
    ∃ g ∈ gs, g.matchesAction issuer t.action = true := by
  simp [ready] at h
  exact h.2

theorem Task.ready_requires_basis [DecidableEq α] (t : Task α) (f : Frame α)
    (issuer : Actor) (gs : List Grant) (h : t.ready f issuer gs = true) :
    t.action.query = f.query ∧ t.prerequisite.evaluate f = some .met := by
  simp [ready] at h
  exact h.1

/-- 何を実施したと記録したか。予定や許可から作らない。 -/
structure Execution where
  task : Edition .task
  actual : Action
  produced : Entity
  record : Provenance
  deriving Repr, DecidableEq

def Execution.corresponds (e : Execution) (t : Task α) : Bool :=
  decide (e.task = t.edition ∧ e.actual = t.action ∧ e.produced = t.output)

/-- 照合する成果の版・基準・根拠。結果は照合時に計算する。 -/
structure Inspection (α : Type) where
  object : Entity
  criterion : Criterion α
  evidence : Frame α
  record : Provenance
  mentions : ∃ k ∈ criterion.test.atoms, k.subject = object

/-- 結論を支えた分岐に、その対象の判定があるか。別の対象だけで成立した選択肢を除く。 -/
def Condition.contributes (e : Condition α) (f : α → Finding) (selected : α → Bool) : Bool :=
  match e with
  | .atom k => selected k && decide (f k = .met ∨ f k = .unmet)
  | .neg x => x.contributes f selected
  | .both l r | .either l r =>
    (decide (l.assess f = e.assess f) && l.contributes f selected) ||
    (decide (r.assess f = e.assess f) && r.contributes f selected)

theorem Condition.contributing_key (e : Condition α) (f : α → Finding) (selected : α → Bool)
    (h : e.contributes f selected = true) :
    ∃ k ∈ e.atoms, selected k = true ∧ (f k = .met ∨ f k = .unmet) := by
  induction e with
  | atom => simpa [contributes,atoms] using h
  | neg _ ih => exact ih h
  | both l r il ir | either l r il ir =>
    simp only [contributes, Bool.or_eq_true, Bool.and_eq_true] at h
    rcases h with ⟨_,hl⟩ | ⟨_,hr⟩
    · obtain ⟨k,mem,rest⟩ := il hl
      exact ⟨k,List.mem_append_left _ mem,rest⟩
    · obtain ⟨k,mem,rest⟩ := ir hr
      exact ⟨k,List.mem_append_right _ mem,rest⟩

def Inspection.contributed [DecidableEq α] (i : Inspection α) : Bool :=
  i.criterion.test.contributes i.evidence.finding (fun k => decide (k.subject = i.object))

inductive CheckResult where
  | notRun | different | outside | noBasis | passed | failed | unresolved (reason : Finding)
  deriving Repr, DecidableEq

def Inspection.result [DecidableEq α] (object : Entity) (c : Criterion α)
    (check : Option (Inspection α)) : CheckResult :=
  match check with
  | none => .notRun
  | some i =>
    if i.object ≠ object ∨ i.criterion ≠ c then .different
    else match c.evaluate i.evidence with
    | none => .outside
    | some .met => if i.contributed then .passed else .noBasis
    | some .unmet => if i.contributed then .failed else .noBasis
    | some other => .unresolved other

theorem Inspection.passed_has_evidence [DecidableEq α] (object : Entity) (c : Criterion α)
    (check : Option (Inspection α)) (h : result object c check = .passed) :
    ∃ i, check = some i ∧ i.object = object ∧ i.criterion = c ∧ i.contributed = true ∧ c.evaluate i.evidence = some .met := by
  cases check with
  | none => contradiction
  | some i =>
    simp only [result] at h
    split at h
    · contradiction
    next same =>
      simp at same
      refine ⟨i,rfl,same.1,same.2,?_⟩
      repeat' first | contradiction | split at h
      exact ⟨by assumption, by assumption⟩


/-- 照合時の項目を具体化した後の依存先。 -/
def Task.dependenciesAt [DecidableEq α] (t : Task α) (f : Frame α) : List Entity :=
  (t.inputs ++ (t.prerequisite.dependencies f).map (·.subject)).eraseDups

end WorkVocabulary
