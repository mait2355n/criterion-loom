import Chain.Statements
import Chain.Independent

/-!
前段で許された出力が後段で除かれる場合も具体例を残す。
選択肢を減らすこと自体は違反とは限らない。採否を対照例から決めない。
-/
namespace Chain
open WorkVocabulary
set_option autoImplicit false
variable {n : Nat}

inductive Change where
  | unchanged | narrower | wider | shifted
  deriving Repr, DecidableEq

structure Delta (n : Nat) where
  lost : Option (Output n)
  added : Option (Output n)

def change (before after : Output n → Bool) : Delta n :=
  ⟨counterexample before after, counterexample after before⟩

def Delta.kind (d : Delta n) : Change :=
  match d.lost,d.added with
  | none,none => .unchanged
  | some _,none => .narrower
  | none,some _ => .wider
  | some _,some _ => .shifted

theorem Delta.same (d : Delta n) :
    d.kind = .unchanged ↔ d.lost = none ∧ d.added = none := by
  unfold kind
  cases d.lost <;> cases d.added <;> simp

theorem unchanged_iff (before after : Output n → Bool) :
    (change before after).kind = .unchanged ↔ ∀ o, before o = after o := by
  rw [Delta.same]
  simp only [change,counterexample_none_iff]
  constructor
  · rintro ⟨a,b⟩ o
    have h := a o
    have g := b o
    cases left : before o <;> cases right : after o <;> simp_all
  · intro h
    simp [h]

theorem lost_example (before after : Output n → Bool) {o : Output n}
    (h : (change before after).lost = some o) :
    before o = true ∧ after o = false :=
  counterexample_some before after h

theorem narrower_keeps_request (before after : Output n → Bool)
    (h : (change before after).kind = .narrower) :
    (∀ o, after o = true → before o = true) ∧
    ∃ o, before o = true ∧ after o = false := by
  have lost : ∀ d : Delta n, d.kind = .narrower → d.added = none ∧ ∃ o, d.lost = some o := by
    intro d
    unfold Delta.kind
    cases d.lost <;> cases d.added <;> simp
  obtain ⟨e,o,eq⟩ := lost _ h
  exact ⟨(counterexample_none_iff _ _).mp e,o,lost_example before after eq⟩

/-- 変更した記述の特定の版に対して行われた判断を別に照会する。 -/
def judgment (pt : ReviewPoint) (owner : Actor) (decisions : List DecisionEvent)
    (c : Claim (Form n)) : Option Verdict :=
  if c.scope.applies pt.query && decide (c.content.atom.subject = pt.object ∧
      c.recordedAt ≤ pt.knownBy) then
    some ((Review.asOf owner decisions pt.knownBy).verdict pt.coverage ⟨pt.query.context,.wording c.edition⟩)
  else none

theorem no_invented_acceptance (pt : ReviewPoint) (owner : Actor) (c : Claim (Form n))
    (events : List DecisionEvent) (h : pt.coverage = .partialHistory) :
    judgment pt owner events c ≠ some .accepted := by
  unfold judgment
  split <;> simp [h,Review.incomplete]
end Chain
