import WorkVocabulary.Claims

/-!
「既読の資料にどう書かれているか」と「作業の条件が揃ったか」を分ける。
前者は Condition.eval。後者は反対の根拠がない経路だけで肯定できるときに限る。
-/
namespace WorkVocabulary
set_option autoImplicit false

/-- 使用する上での判定。実施、採用、正しさの証明を意味しない。 -/
inductive Finding where
  | met | unmet | missing | conflict | unconfirmed
  deriving Repr, DecidableEq

namespace Finding

def ofSupport : Support → Finding
  | .positive => .met
  | .negative => .unmet
  | .missing => .missing
  | .conflict => .conflict

def neg : Finding → Finding
  | .met => .unmet
  | .unmet => .met
  | other => other

/-- 片方だけで否定できる場合に限り、残る疑問が解けても否定は変わらない。 -/
def both : Finding → Finding → Finding
  | .unmet, _ | _, .unmet => .unmet
  | .conflict, _ | _, .conflict => .conflict
  | .unconfirmed, _ | _, .unconfirmed => .unconfirmed
  | .missing, _ | _, .missing => .missing
  | .met, .met => .met

def either (a b : Finding) : Finding := (a.neg.both b.neg).neg

theorem both_met_iff (a b : Finding) : a.both b = .met ↔ a = .met ∧ b = .met := by
  cases a <;> cases b <;> decide

theorem either_met_iff (a b : Finding) : a.either b = .met ↔ a = .met ∨ b = .met := by
  cases a <;> cases b <;> decide

theorem either_unmet_iff (a b : Finding) :
    a.either b = .unmet ↔ a = .unmet ∧ b = .unmet := by
  cases a <;> cases b <;> decide

theorem double_neg (a : Finding) : a.neg.neg = a := by cases a <;> rfl
end Finding

variable {α β : Type}

namespace Condition
def assess (e : Condition α) (lookup : α → Finding) : Finding :=
  match e with
  | .atom k => lookup k
  | .neg c => (c.assess lookup).neg
  | .both x y => (x.assess lookup).both (y.assess lookup)
  | .either x y => (x.assess lookup).either (y.assess lookup)

/-- ある条件の判定に使った式を展開して、さらに手前の依存先を辿れる。 -/
def expand (e : Condition α) (via : α → Condition β) : Condition β :=
  match e with
  | .atom k => via k
  | .neg c => .neg (c.expand via)
  | .both a b => .both (a.expand via) (b.expand via)
  | .either a b => .either (a.expand via) (b.expand via)

theorem assess_expand (e : Condition α) (via : α → Condition β) (f : β → Finding) :
    (e.expand via).assess f = e.assess (fun k => (via k).assess f) := by
  induction e with
  | atom => rfl
  | neg _ ih => simp only [expand,assess,ih]
  | both _ _ il ir | either _ _ il ir => simp only [expand,assess,il,ir]

theorem dependencies_expand (e : Condition α) (via : α → Condition β) :
    (e.expand via).atoms = e.atoms.flatMap (fun k => (via k).atoms) := by
  induction e with
  | atom => simp [expand,atoms]
  | neg _ ih => exact ih
  | both _ _ il ir | either _ _ il ir => simp [expand,atoms,il,ir]

theorem assess_congr (e : Condition α) {f g : α → Finding}
    (h : ∀ k ∈ e.atoms, f k = g k) : e.assess f = e.assess g := by
  induction e with
  | atom k => exact h k (by simp [atoms])
  | neg _ ih => simp only [assess, ih h]
  | both _ _ il ir | either _ _ il ir =>
    have hl := il fun k hk => h k (List.mem_append_left _ hk)
    have hr := ir fun k hk => h k (List.mem_append_right _ hk)
    simp only [assess, hl, hr]

/-- 判定が変化したら、記載した依存先のうち少なくとも一つに差がある。 -/
theorem changed_has_cause (e : Condition α) (f g : α → Finding)
    (h : e.assess f ≠ e.assess g) : ∃ k ∈ e.atoms, f k ≠ g k := by
  apply Classical.byContradiction
  intro none
  exact h (assess_congr e fun k hk => by
    apply Classical.byContradiction
    intro diff
    exact none ⟨k,hk,diff⟩)
end Condition

/-- この組合せを観測根拠として使用できるか。未確認と欠落は区別する。 -/
def Frame.finding [DecidableEq α] (f : Frame α) (key : Atom α) : Finding :=
  if f.coverage = .partialHistory then .unconfirmed
  else if f.gaps.any (f.related key) || !(f.undecided key).isEmpty then .unconfirmed
  else if (f.rules key).any (fun r => r.conflict f) then .conflict
  else if !(f.alternatives key).isEmpty then .unmet
  else .ofSupport (f.support key)

theorem Frame.partial [DecidableEq α] (f : Frame α) (key : Atom α)
    (h : f.coverage = .partialHistory) : f.finding key = .unconfirmed := by
  simp [finding,h]

theorem Frame.met_has_source [DecidableEq α] (f : Frame α) (key : Atom α)
    (h : f.finding key = .met) :
    f.coverage = .throughEnd ∧ (∃ c, c ∈ f.witnesses key .affirm) ∧
    ¬∃ c, c ∈ f.witnesses key .deny := by
  unfold finding at h
  split at h
  · contradiction
  next complete =>
    have full : f.coverage = .throughEnd := by cases hc : f.coverage <;> simp_all
    refine ⟨full, ?_⟩
    repeat' first | contradiction | split at h
    rw [← present_iff, ← present_iff]
    unfold support at h
    cases hy : f.present key .affirm <;> cases hn : f.present key .deny <;> simp_all [Finding.ofSupport, Support.ofBits]

/-- 判定条件とその出所。条件が属する範囲と個々の観測が属する範囲を両方見る。 -/
structure Criterion (α : Type) where
  edition : Edition .check
  scope : Scope
  origin : Provenance
  test : Condition (Atom α)
  deriving Repr, DecidableEq

def Criterion.evaluate [DecidableEq α] (c : Criterion α) (f : Frame α) : Option Finding :=
  if c.scope.applies f.query then some (c.test.assess f.finding) else none

theorem Criterion.outside [DecidableEq α] (c : Criterion α) (f : Frame α)
    (h : c.scope.applies f.query = false) : c.evaluate f = none := by simp [evaluate,h]

/-- 同じ判定項目について、対象範囲と参照する観測の判断が同じなら結果は変わらない。 -/
theorem Criterion.locality [DecidableEq α] (c : Criterion α) (f g : Frame α)
    (q : f.query = g.query) (h : ∀ k ∈ c.test.atoms, f.finding k = g.finding k) :
    c.evaluate f = c.evaluate g := by
  simp only [evaluate,q,c.test.assess_congr h]

/-- 観測の詳細。衝突が他の選択肢で回避できた場合にも、元の問題を保持する。 -/
structure Basis (α : Type) where
  key : Atom α
  state : Finding
  supporting : List (Claim α)
  opposing : List (Claim α)
  uncertain : List (Claim α)
  rules : List Provenance
  gaps : List (Atom α)
  deriving Repr

def Frame.explain [DecidableEq α] (f : Frame α) (key : Atom α) : Basis α :=
  ⟨key, f.finding key, f.witnesses key .affirm, f.witnesses key .deny ++ f.alternatives key,
   f.undecided key, (f.rules key).map (·.origin), f.gaps.filter (f.related key)⟩

def Criterion.bases [DecidableEq α] (c : Criterion α) (f : Frame α) : List (Basis α) :=
  c.test.atoms.map f.explain

theorem Criterion.bases_cover [DecidableEq α] (c : Criterion α) (f : Frame α) :
    (c.bases f).map (·.key) = c.test.atoms := by simp [bases,Frame.explain,Function.comp_def]

theorem Criterion.unrelated_gap [DecidableEq α] (c : Criterion α) (f : Frame α)
    (k : Atom α) (h : ∀ a ∈ c.test.atoms, f.related a k = false) :
    c.evaluate {f with gaps := k :: f.gaps} = c.evaluate f := by
  refine locality c {f with gaps := k :: f.gaps} f rfl ?_
  intro a ha
  have ne : ({f with gaps := k :: f.gaps} : Frame α).related a k = false := h a ha
  simp only [Frame.finding, List.any_cons, ne, Bool.false_or]
  rfl


/-- この資料で照合の対象となる項目。式の項目に加え、同じ一意性規則を受ける記載と未読箇所を拾う。
    原文が別の記載と同じ版を名乗る等の目録の問題は別途 exclude で追う。 -/
def Criterion.dependencies [DecidableEq α] (c : Criterion α) (f : Frame α) : List (Atom α) :=
  let present := f.entries.map (·.content.atom) ++ f.gaps
  (c.test.atoms ++ present.filter (fun a => c.test.atoms.any (fun k => f.related k a))).eraseDups

theorem Criterion.includes_related_gap [DecidableEq α] (c : Criterion α) (f : Frame α)
    (k other : Atom α) (h : k ∈ c.test.atoms) (link : f.related k other = true) (gap : other ∈ f.gaps) :
    other ∈ c.dependencies f := by
  unfold dependencies
  dsimp only
  rw [List.mem_eraseDups]
  exact List.mem_append_right _ (List.mem_filter.mpr
    ⟨List.mem_append_right _ gap,List.any_eq_true.mpr ⟨k,h,link⟩⟩)

end WorkVocabulary
