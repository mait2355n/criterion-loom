import WorkVocabulary.Use

/-! 条件を仮定して示せる帰結と、その条件が実際に成り立つことを分ける。 -/
namespace WorkVocabulary
set_option autoImplicit false
variable {α β : Type}

/-- 指定した解釈の下での論理式。資料中の賛否の数とは独立。 -/
def Condition.Holds (e : Condition α) (meaning : α → Prop) : Prop :=
  match e with
  | .atom k => meaning k
  | .neg x => ¬x.Holds meaning
  | .both x y => x.Holds meaning ∧ y.Holds meaning
  | .either x y => x.Holds meaning ∨ y.Holds meaning

theorem Condition.holds_expand (e : Condition α) (via : α → Condition β) (m : β → Prop) :
    (e.expand via).Holds m ↔ e.Holds (fun k => (via k).Holds m) := by
  induction e with
  | atom => rfl
  | neg _ ih => simp only [expand,Holds,ih]
  | both _ _ il ir | either _ _ il ir => simp only [expand,Holds,il,ir]

/-- A ならば B。この関係を記入するだけでは、含意も前件もまだ証明されていない。 -/
structure Implication (α : Type) where
  premise : Condition α
  consequence : Condition α
  deriving Repr, DecidableEq

def Implication.Valid (r : Implication α) (m : α → Prop) : Prop :=
  r.premise.Holds m → r.consequence.Holds m

theorem Implication.apply (r : Implication α) (m : α → Prop)
    (proof : r.Valid m) (given : r.premise.Holds m) : r.consequence.Holds m := proof given

/-- 必要条件と十分条件の向き。同じ組について逆向きまで保証しない。 -/
def Condition.SufficientFor (a b : Condition α) (m : α → Prop) : Prop :=
  a.Holds m → b.Holds m
def Condition.NecessaryFor (a b : Condition α) (m : α → Prop) : Prop :=
  b.Holds m → a.Holds m

theorem Condition.sufficient_iff_necessary (a b : Condition α) (m : α → Prop) :
    a.SufficientFor b m ↔ b.NecessaryFor a m := Iff.rfl

/-- 制約付きの推論。仮定が実際に成り立つかは独立の確認を要する。 -/
structure Argument (α : Type) where
  origin : Provenance
  scope : Scope
  rule : Implication (Atom α)

/-- 当該の場面における根拠。解釈を利用者が与え、条件の成立も要求する。 -/
structure Argument.Justified (a : Argument α) (q : Query) (m : Atom α → Prop) : Prop where
  here : a.scope.applies q = true
  reasoning : a.rule.Valid m
  grounded : a.rule.premise.Holds m

theorem Argument.conclusion (a : Argument α) (q : Query) (m : Atom α → Prop)
    (h : a.Justified q m) : a.rule.consequence.Holds m :=
  a.rule.apply m h.reasoning h.grounded

/-- 例外を別に記録する。例外についての未記載は「例外なし」の根拠にならない。 -/
structure ExceptionRule (α : Type) where
  base : Condition α
  exception : Condition α

def ExceptionRule.effective (r : ExceptionRule α) : Condition α :=
  r.base.both r.exception.neg

theorem ExceptionRule.met_iff (r : ExceptionRule α) (f : α → Finding) :
    r.effective.assess f = .met ↔ r.base.assess f = .met ∧ r.exception.assess f = .unmet := by
  simp only [effective, Condition.assess, Finding.both_met_iff]
  cases r.exception.assess f <;> simp [Finding.neg]


/-- 既に結論が出た項目だけについて、与えた解釈が判定と整合するという前提。 -/
def Finding.Agrees (s : Finding) (p : Prop) : Prop :=
  (s = .met → p) ∧ (s = .unmet → ¬p)

theorem Finding.agrees_neg (s : Finding) (p : Prop) (h : s.Agrees p) :
    s.neg.Agrees (¬p) := by
  cases s <;> simp_all [Agrees,neg]

theorem Finding.agrees_both (s t : Finding) (p q : Prop) (hs : s.Agrees p) (ht : t.Agrees q) :
    (s.both t).Agrees (p ∧ q) := by
  have no : s.both t = .unmet ↔ s = .unmet ∨ t = .unmet := by
    cases s <;> cases t <;> decide
  constructor
  · intro ok
    obtain ⟨a,b⟩ := (both_met_iff s t).mp ok
    exact ⟨hs.1 a, ht.1 b⟩
  · intro bad hold
    rcases no.mp bad with a | b
    · exact hs.2 a hold.1
    · exact ht.2 b hold.2

theorem Finding.agrees_either (s t : Finding) (p q : Prop) (hs : s.Agrees p) (ht : t.Agrees q) :
    (s.either t).Agrees (p ∨ q) := by
  constructor
  · intro ok
    exact ((either_met_iff s t).mp ok).imp hs.1 ht.1
  · intro bad hold
    obtain ⟨a,b⟩ := (either_unmet_iff s t).mp bad
    exact hold.elim (hs.2 a) (ht.2 b)

/-- 参照した各項目の確定判定が正しいという仮定の下で、組み合わせた式の確定判定も正しい。
    未確認・矛盾・欠落の項目には真偽を要求しない。 -/
theorem Condition.assess_agrees (e : Condition α) (f : α → Finding) (m : α → Prop)
    (ground : ∀ k ∈ e.atoms, (f k).Agrees (m k)) :
    (e.assess f).Agrees (e.Holds m) := by
  induction e with
  | atom k => exact ground k (by simp [atoms])
  | neg _ ih => exact Finding.agrees_neg _ _ (ih ground)
  | both _ _ il ir =>
    exact Finding.agrees_both _ _ _ _ (il fun k hk => ground k (List.mem_append_left _ hk))
      (ir fun k hk => ground k (List.mem_append_right _ hk))
  | either _ _ il ir =>
    exact Finding.agrees_either _ _ _ _ (il fun k hk => ground k (List.mem_append_left _ hk))
      (ir fun k hk => ground k (List.mem_append_right _ hk))

end WorkVocabulary
