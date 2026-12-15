import WorkVocabulary.Production
import Chain.Contract

/-!
0.1.0の記述と対象を使い、要求・仕様・設計の本文ごとに指定された読みから式を得る。
意味の割当ては人またはAIの記録であり、原文からの抽出を証明するものではない。
-/
namespace Chain
open WorkVocabulary
set_option autoImplicit false

abbrev Form (n : Nat) := Condition (Fin n)
abbrev Statements (n : Nat) := Trace (Form n)
variable {n : Nat}

/-- 記述された性質を、測定値の組に当てはめる。 -/
def truth (o : Output n) : Form n → Bool
  | .atom k => o k
  | .neg a => !truth o a
  | .both a b => truth o a && truth o b
  | .either a b => truth o a || truth o b

theorem truth_iff (o : Output n) (f : Form n) :
    truth o f = true ↔ f.Holds (fun i => o i = true) := by
  induction f with
  | atom => rfl
  | neg x ih =>
    simp only [truth,Condition.Holds,← ih]
    cases truth o x <;> decide
  | both x y ih jh | either x y ih jh => simp [truth,Condition.Holds,ih,jh]

def signed (c : Claim (Form n)) : Form n :=
  match c.content.sign with
  | .affirm => c.content.atom.property
  | .deny => .neg c.content.atom.property

def express (c : Claim (Form n)) (o : Output n) : Bool := truth o (signed c)

/-- 成果物の個々の性質を一つずつ測るための、元の語彙による式。 -/
def checkExpr (object : Entity) (e : Form n) : Condition (Atom (Form n)) :=
  e.expand (fun k => .atom ⟨object,.atom k⟩)

theorem checkExpr_iff (object : Entity) (e : Form n) (o : Output n) :
    (checkExpr object e).Holds (fun a => truth o a.property = true) ↔ truth o e = true := by
  unfold checkExpr
  rw [Condition.holds_expand,truth_iff]
  rfl

def makeCriterion (c : Claim (Form n)) (id : Edition .check) : Criterion (Form n) :=
  ⟨id,c.scope,c.origin,checkExpr c.content.atom.subject (signed c)⟩

def contract (t : Statements n) : Contract (Output n) :=
  ⟨express t.request.val,express t.specification.words.val,express t.design.val⟩

def stages (t : Statements n) : List (Claim (Form n)) :=
  [t.request.val,t.specification.words.val,t.design.val]

/-- 同一の版に違う資料や異なる読みの記録を重ねない。 -/
def consistentSources (ps : List Provenance) : Bool :=
  ps.all fun a => ps.all fun b =>
    let s := a.passage.source
    let t := b.passage.source
    decide (s.edition = t.edition → s = t)

inductive LinkIssue where
  | outside | wrongObject | repeatedClaim | inconsistentSource | unknownSpeaker
  | differentCriterion | late | incomplete | unboundReader
  deriving Repr, DecidableEq

def broken {α : Type} (issue : α) (ok : Bool) : List α := if ok then [] else [issue]

theorem broken_empty {α : Type} (issue : α) (ok : Bool) :
    broken issue ok = [] ↔ ok = true := by cases ok <;> simp [broken]

/-- 有効時点のほかに、どこまでの情報を使ったか、どの版の成果を調べるかを持つ。 -/
structure ReviewPoint where
  query : Query
  knownBy : Nat
  coverage : Coverage
  object : Entity
  deriving Repr, DecidableEq

def material (t : Statements n) : List Provenance :=
  (stages t).map (·.origin) ++ [t.rationale,t.specification.basis,t.specification.criterion.origin]

/-- 原文が何を意味すると判断したかの引き受け手を必ず残す。
    採否は別の判断で、話者が人間でも承認にはならない。 -/
def linkIssues (t : Statements n) (pt : ReviewPoint) : List LinkIssue :=
  let rows := stages t
  let spec := t.specification
  broken .outside (t.applies pt.query) ++
  broken .wrongObject (rows.all fun c => decide (c.content.atom.subject = pt.object)) ++
  broken .repeatedClaim (decide (rows.map (·.edition)).Nodup) ++
  broken .inconsistentSource (consistentSources (material t)) ++
  broken .unknownSpeaker (rows.all fun c => c.origin.passage.source.speaker.confirmed.isSome) ++
  broken .unboundReader (rows.all fun c => c.origin.interpreter.confirmed.isSome) ++
  broken .differentCriterion (decide (spec.criterion = makeCriterion spec.words.val spec.criterion.edition)) ++
  broken .late (rows.all fun c => decide (c.recordedAt ≤ pt.knownBy)) ++
  broken .incomplete (decide (pt.coverage = .throughEnd))

theorem links_must_match (t : Statements n) (pt : ReviewPoint) (ok : linkIssues t pt = []) :
    t.applies pt.query = true ∧
    (∀ c ∈ stages t, c.content.atom.subject = pt.object) ∧
    t.specification.criterion = makeCriterion t.specification.words.val t.specification.criterion.edition ∧
    pt.coverage = .throughEnd := by
  simp only [linkIssues,List.append_eq_nil_iff,broken_empty,List.all_eq_true,decide_eq_true_eq] at ok
  rcases ok with ⟨⟨⟨⟨⟨⟨⟨⟨a,b⟩,_⟩,_⟩,_⟩,_⟩,c⟩,_⟩,d⟩
  exact ⟨a,b,c,d⟩

theorem new_evidence_required (t : Statements n) (pt : ReviewPoint)
    (partialRead : pt.coverage = .partialHistory) : linkIssues t pt ≠ [] := by
  intro clear
  exact absurd (links_must_match t pt clear).2.2.2 (by simp [partialRead])

/-- すべての値で、仕様の測定式は記述された肯否ごとの式の意味と一致する。 -/
theorem bound_spec (t : Statements n) (pt : ReviewPoint) (ok : linkIssues t pt = [])
    (o : Output n) :
    t.specification.criterion.test.Holds (fun a => truth o a.property = true) ↔
      (contract t).spec o = true := by
  rw [(links_must_match t pt ok).2.2.1]
  exact checkExpr_iff _ _ _

end Chain
