import WorkVocabulary.Origin
import WorkVocabulary.Conditions

/-!
対象ごとに、何について述べたかと、どういう立場から述べたかを保つ。
α は制作分野ごとに追加する性質。型の選択、原文の解釈、出所の真正性は入力側の責任。
-/
namespace WorkVocabulary
set_option autoImplicit false

/-- 対象の版と性質の組。「その対象がその性質をもつ」を最小単位とする。 -/
structure Atom (α : Type) where
  subject : Entity
  property : α
  deriving Repr, DecidableEq

inductive Polarity where
  | affirm | deny
  deriving Repr, DecidableEq

/-- 内容に掛かる否定。規則そのものの否定とも、記述がないこととも別。 -/
structure Literal (α : Type) where
  atom : Atom α
  sign : Polarity
  deriving Repr, DecidableEq

inductive Modality where
  | required | forbidden | permitted | preferred
  deriving Repr, DecidableEq

/-- 規則がある、又はその規則を否定する。対象となる行為の否定は Literal 側。 -/
structure Norm where
  mode : Modality
  sign : Polarity
  deriving Repr, DecidableEq

theorem Norm.no_duty_ne_ban :
    (⟨.required, .deny⟩ : Norm) ≠ ⟨.forbidden, .affirm⟩ := by decide

/-- 同じ内容を目標とする、問う、仮定する、観測する等の区別。 -/
inductive Role where
  | objective | question | proposal | request | rule (norm : Norm)
  | constraint | specification | design | assumption | hypothesis
  | report | observation | inference
  deriving Repr, DecidableEq

/-- 一箇所に一つの読み。原文を残し、書き込み時点と効力の期間を分ける。 -/
structure Claim (α : Type) where
  edition : Edition .claim
  scope : Scope
  origin : Provenance
  recordedAt : Nat
  role : Role
  content : Literal α
  deriving Repr, DecidableEq

/-- 同じ表記を二つの概念に対応付けても、用例の箇所と判断根拠が消えない。 -/
structure Reference (k : SortKey) where
  occurrence : Passage
  named : Labelled k
  compared : Labelled k
  relation : Link
  basis : Provenance
  exact : occurrence.literal = named.label

def Reference.identity {k : SortKey} (r : Reference k) : Identity :=
  identify r.relation r.named r.compared

/-- 同時に成り立つ項目を一つまでに限る取決め。値をあらかじめ列挙せず、対象の条件を指定する。 -/
structure SingleChoice (α : Type) where
  scope : Scope
  origin : Provenance
  includes : Atom α → Bool

/-- 調査対象の版と利用時点、どこまで調べて記録したか。資料の抜け自体を発見するものではない。 -/
structure Frame (α : Type) where
  query : Query
  knownBy : Nat
  coverage : Coverage
  sources : List Source
  entries : List (Claim α)
  /-- 全体の末尾を読めても、個別の参照先に未読部分がある場合。 -/
  gaps : List (Atom α) := []
  exclusive : List (SingleChoice α) := []

/-- 記載を直接の観測根拠にできない理由。採否や発言の真偽を表さない。 -/
inductive Exclusion where
  | later | elsewhere | notObservation | indirect | unknownSpeaker
  | sourceAbsent | sourceCollision | claimCollision
  deriving Repr, DecidableEq

namespace Frame
variable {α : Type} [DecidableEq α]

/-- 以後に届く記録は過去の照会の材料にしない。資料目録もその時点のものを渡す。 -/
def exclude (f : Frame α) (c : Claim α) : Option Exclusion :=
  let s := c.origin.passage.source
  if c.recordedAt > f.knownBy then some .later
  else if !c.scope.applies f.query then some .elsewhere
  else if c.role ≠ .observation then some .notObservation
  else if c.origin.voice ≠ .direct then some .indirect
  else if s.speaker.confirmed.isNone then some .unknownSpeaker
  else if s ∉ f.sources then some .sourceAbsent
  else if f.sources.any (fun t => decide (t.edition = s.edition ∧ t ≠ s)) then some .sourceCollision
  else if f.entries.any (fun d => decide (d.recordedAt ≤ f.knownBy ∧ d.edition = c.edition ∧ d ≠ c))
    then some .claimCollision
  else none

/-- 記載の有無を出所のある行で照会する。肯定・否定のどちらも残す。 -/
def witnesses (f : Frame α) (key : Atom α) (side : Polarity) : List (Claim α) :=
  f.entries.filter fun c => decide (c.content = ⟨key,side⟩ ∧ f.exclude c = none)

def present (f : Frame α) (key : Atom α) (side : Polarity) : Bool :=
  !(f.witnesses key side).isEmpty

/-- 観測として照合できた行の分布。既読分の集計であり、現行の判断は別途行う。 -/
def support (f : Frame α) (key : Atom α) : Support :=
  .ofBits (f.present key .affirm) (f.present key .deny)

/-- 利用前に照合を要する観測。別時点や別用途、伝聞、提案の行は対象外。 -/
def needsReview (f : Frame α) (c : Claim α) : Bool :=
  match f.exclude c with
  | some .sourceAbsent | some .sourceCollision | some .claimCollision | some .unknownSpeaker => true
  | _ => false

def disputed (f : Frame α) (key : Atom α) : List (Claim α) :=
  f.entries.filter fun c => decide (c.content.atom = key) && f.needsReview c

theorem witness_iff (f : Frame α) (k : Atom α) (p : Polarity) (c : Claim α) :
    c ∈ f.witnesses k p ↔ c ∈ f.entries ∧ c.content = ⟨k,p⟩ ∧ f.exclude c = none := by
  simp [witnesses]

theorem admissible (f : Frame α) (c : Claim α) (ok : f.exclude c = none) :
    c.recordedAt ≤ f.knownBy ∧ c.scope.applies f.query = true ∧
    c.role = .observation ∧ c.origin.voice = .direct ∧
    c.origin.passage.source.speaker.confirmed ≠ none ∧ c.origin.passage.source ∈ f.sources := by
  unfold exclude at ok
  dsimp only at ok
  repeat' first | contradiction | split at ok
  all_goals simp_all

theorem only_observations (f : Frame α) (k : Atom α) (p : Polarity) (c : Claim α)
    (h : c ∈ f.witnesses k p) : c.role = .observation :=
  (f.admissible c ((witness_iff _ _ _ _).mp h).2.2).2.2.1

theorem present_iff (f : Frame α) (k : Atom α) (p : Polarity) :
    f.present k p = true ↔ ∃ c, c ∈ f.witnesses k p := by
  unfold present
  cases f.witnesses k p <;> simp

theorem conflict_iff (f : Frame α) (k : Atom α) :
    f.support k = .conflict ↔
      (∃ c, c ∈ f.witnesses k .affirm) ∧ (∃ c, c ∈ f.witnesses k .deny) := by
  rw [← present_iff, ← present_iff]
  unfold support
  cases f.present k .affirm <;> cases f.present k .deny <;> decide

theorem unrecorded_is_missing (f : Frame α) (k : Atom α)
    (h : ∀ c ∈ f.entries, c.content.atom ≠ k) : f.support k = .missing := by
  have absent (p : Polarity) : f.witnesses k p = [] := by
    apply List.eq_nil_iff_forall_not_mem.mpr
    intro c hx
    obtain ⟨hm,hc,_⟩ := (witness_iff _ _ _ _).mp hx
    exact h c hm (congrArg Literal.atom hc)
  simp [support,present,absent,Support.ofBits]
end Frame


/-- 参照先や用途を未確定のまま記録するための読み。原文箇所が分かれば残せる。 -/
structure Reading (α : Type) where
  edition : Edition .claim
  origin : Provenance
  recordedAt : Nat
  scope : Known Scope
  subject : Known Entity
  property : Known α
  role : Known Role
  sign : Known Polarity
  deriving Repr, DecidableEq

inductive Unbound where
  | scope | subject | property | role | sign
  deriving Repr, DecidableEq

namespace Reading
variable {α : Type}

def unresolved (r : Reading α) : List Unbound :=
  (if r.scope.confirmed.isNone then [.scope] else []) ++
  (if r.subject.confirmed.isNone then [.subject] else []) ++
  (if r.property.confirmed.isNone then [.property] else []) ++
  (if r.role.confirmed.isNone then [.role] else []) ++
  (if r.sign.confirmed.isNone then [.sign] else [])

/-- 未確定の項目を既定値で埋めない。全項目の特定後も問いは問いのまま。 -/
def toClaim? (r : Reading α) : Option (Claim α) := do
  let scope ← r.scope.confirmed
  let subject ← r.subject.confirmed
  let property ← r.property.confirmed
  let role ← r.role.confirmed
  let sign ← r.sign.confirmed
  return ⟨r.edition,scope,r.origin,r.recordedAt,role,⟨⟨subject,property⟩,sign⟩⟩

theorem identified_only (r : Reading α) (c : Claim α) (h : r.toClaim? = some c) :
    r.scope = .identified c.scope ∧ r.subject = .identified c.content.atom.subject ∧
    r.property = .identified c.content.atom.property ∧ r.role = .identified c.role ∧
    r.sign = .identified c.content.sign ∧ r.origin = c.origin := by
  unfold toClaim? at h
  cases hs : r.scope.confirmed <;> simp [hs] at h
  cases ht : r.subject.confirmed <;> simp [ht] at h
  cases hp : r.property.confirmed <;> simp [hp] at h
  cases hr : r.role.confirmed <;> simp [hr] at h
  cases hg : r.sign.confirmed <;> simp [hg] at h
  subst c
  exact ⟨(Known.confirmed_iff _ _).mp hs, (Known.confirmed_iff _ _).mp ht,
    (Known.confirmed_iff _ _).mp hp, (Known.confirmed_iff _ _).mp hr,
    (Known.confirmed_iff _ _).mp hg,rfl⟩

end Reading


variable {α : Type} [DecidableEq α]

def SingleChoice.readings (s : SingleChoice α) (f : Frame α) : List (Claim α) :=
  f.entries.filter fun c =>
    s.includes c.content.atom && decide (c.content.sign = .affirm ∧ f.exclude c = none)

def SingleChoice.conflict (s : SingleChoice α) (f : Frame α) : Bool :=
  let rs := s.readings f
  rs.any fun c => f.present c.content.atom .deny ||
    rs.any fun d => decide (d.content.atom ≠ c.content.atom)

/-- この問いに適用できる取決めのみ。 -/
def Frame.rules (f : Frame α) (k : Atom α) : List (SingleChoice α) :=
  f.exclusive.filter fun r => r.scope.applies f.query && r.includes k

def Frame.related (f : Frame α) (k other : Atom α) : Bool :=
  decide (k = other) || (f.rules k).any (fun r => r.includes other)

def Frame.alternatives (f : Frame α) (k : Atom α) : List (Claim α) :=
  f.entries.filter fun c => f.related k c.content.atom &&
    decide (c.content.atom ≠ k ∧ c.content.sign = .affirm ∧ f.exclude c = none)

def Frame.undecided (f : Frame α) (k : Atom α) : List (Claim α) :=
  f.entries.filter fun c => f.related k c.content.atom &&
    f.needsReview c

end WorkVocabulary
