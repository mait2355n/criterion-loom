import WorkVocabulary.Core

/-! 一つの発言にも、発案者・話者・文案の作者・解釈者があり得る。承認者は別の判断記録で表す。 -/
namespace WorkVocabulary
set_option autoImplicit false

inductive ActorKind where
  | person | ai | group
  deriving Repr, DecidableEq

/-- 人かAIかと、誰であるかを区別する。役割の推定や認証はしない。 -/
structure Actor where
  id : Id .agent
  kind : ActorKind
  deriving Repr, DecidableEq

/-- 原発言または資料の特定の版。整形前の本文を保持する。 -/
structure Source where
  edition : Edition .source
  speaker : Known Actor
  writer : Known Actor
  text : String
  deriving Repr, DecidableEq

/-- 先頭を0とするUnicode符号位置。右端は範囲に含めない。 -/
structure Passage where
  source : Source
  first : Nat
  stop : Nat
  nonempty : first < stop
  inside : stop ≤ source.text.length
  deriving Repr, DecidableEq

/-- 引用文は位置から復元する。要約文をここに格納しない。 -/
def Passage.literal (p : Passage) : String :=
  String.ofList ((p.source.text.toList.drop p.first).take (p.stop - p.first))

def Source.locate (s : Source) (a b : Nat) (quote : String) : Option Passage := do
  if h : a < b ∧ b ≤ s.text.length then
    let p : Passage := ⟨s, a, b, h.1, h.2⟩
    if p.literal = quote then some p else none
  else none

theorem Source.located (s : Source) (a b : Nat) (q : String) (p : Passage)
    (h : s.locate a b q = some p) :
    p.source = s ∧ p.first = a ∧ p.stop = b ∧ p.literal = q := by
  unfold locate at h
  split at h
  · dsimp only at h
    split at h
    · cases Option.some.inj h
      exact ⟨rfl,rfl,rfl,by assumption⟩
    · contradiction
  · contradiction

theorem Passage.replay (p : Passage) :
    p.source.locate p.first p.stop p.literal = some p := by
  cases p with
  | mk s a b nonempty inside => simp [Source.locate,nonempty,inside]

inductive Voice where
  | direct | quotation | paraphrase | interpretation
  deriving Repr, DecidableEq

/-- 情報の来歴。書き直した者が元の発言をしたとは限らない。 -/
structure Provenance where
  passage : Passage
  originator : Known Actor
  formulator : Known Actor
  interpreter : Known Actor
  voice : Voice
  deriving Repr, DecidableEq

/-- その人が直接表明したという対応付け。文の意味や本人性までは証明しない。 -/
def Provenance.directBy (p : Provenance) (a : Actor) : Bool :=
  decide (p.voice = .direct ∧ p.passage.source.speaker = .identified a)

theorem Provenance.quoted_not_direct (p : Provenance) (a : Actor)
    (h : p.voice = .quotation) : p.directBy a = false := by simp [directBy,h]

theorem Provenance.no_guess (p : Provenance) (a b : Actor)
    (h : p.passage.source.speaker = .candidate b) : p.directBy a = false := by
  simp [directBy,h]

/-- 定義は、概念の版と適用範囲を特定し、何が該当するかを述語で示す。
    表記が似ていても述語は異なり得る。説明文自体を証明には使わない。 -/
structure Definition (α : Type) where
  concept : Concept
  preferred : String
  scope : Scope
  origin : Provenance
  denotes : α → Prop

variable {α : Type}

/-- この定義で「該当」と言える条件。採否や使用許可とは独立。 -/
def Definition.Applies (d : Definition α) (q : Query) (x : α) : Prop :=
  d.scope.applies q = true ∧ d.denotes x

theorem Definition.out_of_scope (d : Definition α) (q : Query) (x : α)
    (h : d.scope.applies q = false) : ¬d.Applies q x := by simp [Applies,h]

theorem Definition.rename_keeps_meaning (d : Definition α) (newName : String)
    (q : Query) (x : α) :
    ({d with preferred := newName} : Definition α).Applies q x ↔ d.Applies q x := Iff.rfl


def Source.whole (s : Source) (h : 0 < s.text.length) : Passage :=
  ⟨s, 0, s.text.length, h, Nat.le_refl _⟩

theorem Source.whole_literal (s : Source) (h : 0 < s.text.length) :
    (s.whole h).literal = s.text := by
  simp only [whole, Passage.literal, List.drop_zero, Nat.sub_zero]
  rw [List.take_of_length_le (by exact Nat.le_refl _), String.ofList_toList]


/-- 該当性を決定できる定義だけを計算に使う。範囲外と、範囲内だが非該当を区別。 -/
def Definition.test (d : Definition α) (q : Query) (x : α) [Decidable (d.denotes x)] : Option Bool :=
  if d.scope.applies q then some (decide (d.denotes x)) else none

theorem Definition.test_iff (d : Definition α) (q : Query) (x : α) [Decidable (d.denotes x)] :
    d.test q x = some true ↔ d.Applies q x := by
  simp [test,Applies]

end WorkVocabulary
