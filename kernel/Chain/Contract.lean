import Chain.Logic
import WorkVocabulary.Reasoning

/-! 一つの例に適合することと、許された任意の実装で成り立つことを区別する。 -/
namespace Chain
set_option autoImplicit false

/-- 成果物に何を求めるか。三者は同じ成果物をそれぞれ独立に判定できる。 -/
structure Contract (O : Type) where
  request : O → Bool
  spec : O → Bool
  design : O → Bool

variable {I O R : Type}

/-- 対象として認める入力、動く実装、実物から性質を測る手順。 -/
structure Implementation (I R O : Type) where
  domain : I → Bool
  build : I → R
  observe : I → R → O

namespace Contract
/-- 「許される設計が一つもない」ことによる見かけ上の成功を排除する。 -/
structure Sound (c : Contract O) : Prop where
  feasible : ∃ o, c.design o = true
  spec_implies_request : ∀ o, c.spec o = true → c.request o = true
  design_implies_spec : ∀ o, c.design o = true → c.spec o = true

theorem Sound.meets {c : Contract O} (h : Sound c) (o : O) (d : c.design o = true) :
    c.request o = true := h.spec_implies_request o (h.design_implies_spec o d)

/-- 本当に使う実装と観測方法を指定する。入力領域が空の場合は成立しない。 -/
structure Realized (c : Contract O) (p : Implementation I R O) : Prop where
  inhabited : ∃ i, p.domain i = true
  implements : ∀ i, p.domain i = true → c.design (p.observe i (p.build i)) = true

theorem end_to_end {c : Contract O} {p : Implementation I R O} (rules : c.Sound)
    (impl : c.Realized p) (i : I) (ok : p.domain i = true) :
    c.request (p.observe i (p.build i)) = true :=
  rules.meets _ (impl.implements i ok)

theorem design_exists {c : Contract O} {p : Implementation I R O} (impl : c.Realized p) :
    ∃ o, c.design o = true := by
  obtain ⟨i,h⟩ := impl.inhabited
  exact ⟨_,impl.implements i h⟩

/-- 出力の検査を他の実装について流用しない。比較対象は実物そのもの。 -/
theorem inspected_same_build {c : Contract O} {p : Implementation I R O} (rules : c.Sound)
    (impl : c.Realized p) (i : I) (ok : p.domain i = true) (tested : R)
    (same : tested = p.build i) : c.request (p.observe i tested) = true := by
  rw [same]
  exact end_to_end rules impl i ok

theorem not_universal {c : Contract O} {p : Implementation I R O} (rules : c.Sound)
    (i : I) (ok : p.domain i = true) (bad : c.request (p.observe i (p.build i)) = false) :
    ¬ c.Realized p := by
  intro impl
  have t := end_to_end rules impl i ok
  simp [bad] at t
end Contract

inductive Fault where
  | emptyRequest | emptySpec | emptyDesign
  | weakSpec | weakDesign
  | missRequest | missSpec | missDesign
  deriving Repr, DecidableEq

def Fault.tag : Fault → String
  | .emptyRequest => "empty-request"
  | .emptySpec => "empty-spec"
  | .emptyDesign => "empty-design"
  | .weakSpec => "weak-spec"
  | .weakDesign => "weak-design"
  | .missRequest => "miss-request"
  | .missSpec => "miss-spec"
  | .missDesign => "miss-design"

def Contract.test (c : Contract O) (actual : O) : List Fault :=
  (if c.request actual then [] else [.missRequest]) ++
  (if c.spec actual then [] else [.missSpec]) ++
  (if c.design actual then [] else [.missDesign])

theorem Contract.test_iff (c : Contract O) (actual : O) :
    c.test actual = [] ↔
      c.request actual = true ∧ c.spec actual = true ∧ c.design actual = true := by
  unfold test
  cases c.request actual <;> cases c.spec actual <;> cases c.design actual <;> decide

variable {n : Nat}

/-- 各段の成立例と、弱過ぎる仕様・設計を示す具体的な出力。 -/
structure Analysis (n : Nat) where
  request : Option (Output n)
  spec : Option (Output n)
  design : Option (Output n)
  weakSpec : Option (Output n)
  weakDesign : Option (Output n)

def Contract.analyze (c : Contract (Output n)) : Analysis n :=
  ⟨witness c.request, witness c.spec, witness c.design,
    counterexample c.spec c.request, counterexample c.design c.spec⟩

def Analysis.problems (a : Analysis n) : List Fault :=
  (if a.request.isNone then [.emptyRequest] else []) ++
  (if a.spec.isNone then [.emptySpec] else []) ++
  (if a.design.isNone then [.emptyDesign] else []) ++
  (if a.weakSpec.isSome then [.weakSpec] else []) ++
  (if a.weakDesign.isSome then [.weakDesign] else [])

def Contract.evaluate (c : Contract (Output n)) (actual : Output n) : List Fault :=
  c.analyze.problems ++ c.test actual

theorem Analysis.clear (a : Analysis n) :
    a.problems = [] ↔ a.request ≠ none ∧ a.spec ≠ none ∧ a.design ≠ none ∧
      a.weakSpec = none ∧ a.weakDesign = none := by
  simp [problems]

theorem witness_exists (p : Output n → Bool) : witness p ≠ none ↔ ∃ x, p x = true := by
  constructor
  · intro ok
    cases h : witness p with
    | none => contradiction
    | some x => exact ⟨x,witness_some p h⟩
  · rintro ⟨x,h⟩ no
    exact Bool.false_ne_true (((witness_none_iff p).mp no x).symm.trans h)

theorem Contract.no_problems_iff (c : Contract (Output n)) :
    c.analyze.problems = [] ↔ c.Sound := by
  rw [Analysis.clear]
  simp only [analyze, witness_exists, counterexample_none_iff]
  constructor
  · rintro ⟨_,_,d,rs,sd⟩
    exact ⟨d,rs,sd⟩
  · intro h
    obtain ⟨x,hx⟩ := h.feasible
    exact ⟨⟨x,h.meets x hx⟩, ⟨x,h.design_implies_spec x hx⟩, ⟨x,hx⟩,
      h.spec_implies_request,h.design_implies_spec⟩

theorem Contract.clear_iff (c : Contract (Output n)) (o : Output n) :
    c.evaluate o = [] ↔ c.Sound ∧ c.design o = true := by
  simp only [evaluate,List.append_eq_nil_iff,no_problems_iff,test_iff]
  constructor
  · exact fun h => ⟨h.1,h.2.2.2⟩
  · exact fun ⟨h,d⟩ => ⟨h,h.meets _ d,h.design_implies_spec _ d,d⟩

end Chain
