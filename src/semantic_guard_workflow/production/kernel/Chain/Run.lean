import Chain.Evidence
namespace Chain
open WorkVocabulary
set_option autoImplicit false

/-! 検査票を作業と出力に結び付ける。結果から採否や実行許可を作る経路はない。 -/
variable {I R : Type} {n : Nat}

/-- 実行時に比較する記録。実装名が同じでも入力・読み・検査条件まで同じとは限らない。 -/
structure Binding (I : Type) (n : Nat) where
  input : I
  implementation : Entity
  task : Edition .task
  action : Action
  inputs : List Entity
  prerequisite : Criterion (Form n)
  point : ReviewPoint
  claims : List (Claim (Form n))
  notes : List Provenance
  criterion : Criterion (Form n)
  reasons : Evidence n
  deriving DecidableEq

structure Plan (I R : Type) (n : Nat) where
  subject : ReviewPoint
  statements : Statements n
  task : WorkVocabulary.Task (Form n)
  implementation : Entity
  program : Implementation I R (Output n)
  input : I
  basis : Frame (Form n)

def Plan.bind (p : Plan I R n) : Binding I n :=
  ⟨p.input,p.implementation,p.task.edition,p.task.action,p.task.inputs,p.task.prerequisite,
    p.subject,stages p.statements,material p.statements,p.statements.specification.criterion,
    evidenceFor p.basis p.task.prerequisite.test.atoms⟩

/-- 比較のために実装を実行する純粋な関数。外部操作の実行や許可はしない。 -/
def Plan.build (p : Plan I R n) : R := p.program.build p.input

structure Record (I R : Type) (n : Nat) where
  bound : Binding I n
  actual : R
  execution : Execution

structure Exam (I R : Type) (n : Nat) where
  bound : Binding I n
  sample : R
  inspection : Inspection (Form n)

inductive ErrorAt where
  | link (problem : LinkIssue)
  | query | subject | outsideInput | basis
  | implementation | noRun | changedPlan | otherOperation | differentBuild
  | noExam | oldExam | otherCopy | otherTime | badCheck (why : CheckResult)
  | measurement (key : Nat)
  | sourceConflict | claimConflict | indirectRun | indirectExam | prematureExam
  | contract (problem : Fault)
  deriving Repr, DecidableEq

def Plan.keys (p : Plan I R n) : List (Fin n) :=
  ((stages p.statements).flatMap fun c => (signed c).atoms).eraseDups

def Plan.firstChecks (p : Plan I R n) : List ErrorAt :=
  (linkIssues p.statements p.subject).map ErrorAt.link ++
  broken .query (decide (p.task.action.query = p.subject.query ∧
    p.basis.query = p.subject.query ∧ p.basis.knownBy ≤ p.subject.knownBy)) ++
  broken .subject (decide (p.task.output = p.subject.object)) ++
  broken .implementation (decide (p.implementation ∈ p.task.inputs)) ++
  broken .outsideInput (p.program.domain p.input) ++
  broken .basis (decide (p.task.prerequisite.evaluate (asKnown p.basis) = some .met))

variable [DecidableEq I] [DecidableEq R]

def inspectFinding (f : Finding) (b : Bool) : Bool :=
  match f with
  | .met => b
  | .unmet => !b
  | _ => true

theorem finding_checked (f : Finding) (b : Bool) :
    inspectFinding f b = true ↔ f.Agrees (b = true) := by
  cases f <;> cases b <;> simp [inspectFinding, Finding.Agrees]

/-- 確定した観測が実物の測定値に反する場合だけを拾う。未確認の採点は基準の式が行う。 -/
def Plan.differences (p : Plan I R n) (sample : R) (i : Inspection (Form n)) : List ErrorAt :=
  let measured := p.program.observe p.input sample
  p.keys.filterMap fun k =>
    if inspectFinding ((asKnown i.evidence).finding ⟨p.subject.object,.atom k⟩) (measured k)
    then none else some (.measurement k.val)

def Plan.crossIssues (p : Plan I R n) (a : Record I R n) (e : Exam I R n) : List ErrorAt :=
  let i := e.inspection
  let relevant := p.keys.map fun k => (⟨p.subject.object,.atom k⟩ : Atom (Form n))
  let before := evidenceFor p.basis p.task.prerequisite.test.atoms
  let after := evidenceFor i.evidence (i.criterion.test.atoms ++ relevant)
  let receipts := [p.task.prerequisite.origin,a.execution.record,i.criterion.origin,i.record]
  let allDocs := ((material p.statements ++ receipts).map (·.passage.source) ++
    before.documents ++ after.documents).eraseDups
  let rows := stages p.statements ++ before.claims ++ after.claims
  broken .sourceConflict (sourceAgreement allDocs) ++
  broken .claimConflict (claimAgreement rows) ++
  broken .indirectExam (directRecord i.record) ++
  broken .prematureExam (decide (p.basis.knownBy ≤ i.evidence.knownBy) &&
    (stages p.statements).all fun c => decide (c.recordedAt ≤ i.evidence.knownBy))

def Plan.checkExam (p : Plan I R n) (a : Record I R n) (exam : Option (Exam I R n)) :
    List ErrorAt :=
  match exam with
  | none => [.noExam]
  | some e =>
    let i := {e.inspection with evidence := asKnown e.inspection.evidence}
    let result := Inspection.result p.subject.object p.statements.specification.criterion (some i)
    broken .oldExam (decide (e.bound = p.bind)) ++
    broken .otherCopy (decide (e.sample = a.actual)) ++
    broken .otherTime (decide (i.evidence.query = p.subject.query ∧
      i.evidence.knownBy ≤ p.subject.knownBy ∧ i.evidence.coverage = .throughEnd)) ++
    broken (.badCheck result) (decide (result = .passed)) ++
    (p.crossIssues a e ++ p.differences e.sample e.inspection)

def Plan.checkRun (p : Plan I R n) (a : Record I R n) : List ErrorAt :=
  broken .changedPlan (decide (a.bound = p.bind)) ++
  broken .otherOperation (a.execution.corresponds p.task) ++
  broken .differentBuild (decide (a.actual = p.build)) ++
  broken .indirectRun (directRecord a.execution.record)

/-- 実物適合、仕様と設計の整合、実装の再現、検査票の対応を別々に残す。 -/
def Plan.review (p : Plan I R n) (r : Option (Record I R n)) (exam : Option (Exam I R n)) :
    List ErrorAt :=
  let law := contract p.statements
  let common := p.firstChecks ++ law.analyze.problems.map ErrorAt.contract
  match r with
  | none => common ++ [.noRun]
  | some a => common ++ p.checkRun a ++
      (law.test (p.program.observe p.input a.actual)).map ErrorAt.contract ++ p.checkExam a exam

omit [DecidableEq I] [DecidableEq R] in
theorem Plan.firstChecks_ok (p : Plan I R n) (ok : p.firstChecks = []) :
    linkIssues p.statements p.subject = [] ∧ p.task.output = p.subject.object ∧
    p.program.domain p.input = true ∧ p.task.prerequisite.evaluate (asKnown p.basis) = some .met := by
  simp only [firstChecks,List.append_eq_nil_iff,List.map_eq_nil_iff,broken_empty,decide_eq_true_eq] at ok
  rcases ok with ⟨⟨⟨⟨⟨a,_⟩,b⟩,_⟩,c⟩,d⟩
  exact ⟨a,b,c,d⟩

theorem Plan.run_ok (p : Plan I R n) (a : Record I R n) (ok : p.checkRun a = []) :
    a.bound = p.bind ∧ a.execution.corresponds p.task = true ∧ a.actual = p.build := by
  simp only [checkRun,List.append_eq_nil_iff,broken_empty,decide_eq_true_eq] at ok
  exact ⟨ok.1.1.1,ok.1.1.2,ok.1.2⟩

theorem Plan.exam_ok (p : Plan I R n) (a : Record I R n) (e : Exam I R n)
    (ok : p.checkExam a (some e) = []) :
    e.bound = p.bind ∧ e.sample = a.actual ∧
    Inspection.result p.subject.object p.statements.specification.criterion
      (some {e.inspection with evidence := asKnown e.inspection.evidence}) = .passed := by
  simp only [checkExam,List.append_eq_nil_iff,broken_empty,decide_eq_true_eq] at ok
  rcases ok with ⟨⟨⟨⟨b,s⟩,_⟩,pass⟩,_⟩
  exact ⟨b,s,pass⟩

/-- 緑の表示には実施記録と検査の両方があり、照合した実物は同じもの。 -/
theorem Plan.review_has_run (p : Plan I R n) (r : Option (Record I R n)) (e : Option (Exam I R n))
    (ok : p.review r e = []) :
    ∃ a i, r = some a ∧ e = some i ∧ a.bound = p.bind ∧ i.bound = p.bind ∧
      i.sample = a.actual ∧ a.actual = p.build ∧ a.execution.corresponds p.task = true ∧
      Inspection.result p.subject.object p.statements.specification.criterion
        (some {i.inspection with evidence := asKnown i.inspection.evidence}) = .passed := by
  cases r with
  | none => simp [review] at ok
  | some a =>
    cases e with
    | none => simp [review,checkExam] at ok
    | some i =>
      simp only [review,List.append_eq_nil_iff] at ok
      obtain ⟨b,ex,copy⟩ := p.run_ok a ok.1.1.2
      obtain ⟨tag,same,pass⟩ := p.exam_ok a i ok.2
      exact ⟨a,i,rfl,rfl,b,tag,same,copy,ex,pass⟩

/-- 検査で通した実物について、再実行した結果が要求を満たす。別の入力まで一般化しない。 -/
theorem Plan.checked_meets_request (p : Plan I R n) (r : Option (Record I R n)) (e : Option (Exam I R n))
    (ok : p.review r e = []) :
    (contract p.statements).Sound ∧ (contract p.statements).request (p.program.observe p.input p.build) = true := by
  obtain ⟨a,i,rfl,rfl,_,_,_,same,_⟩ := p.review_has_run r e ok
  simp only [review,List.append_eq_nil_iff,List.map_eq_nil_iff] at ok
  have law := (Contract.no_problems_iff _).mp ok.1.1.1.2
  rw [← same]
  exact ⟨law,law.meets _ ((Contract.test_iff _ _).mp ok.1.2).2.2⟩

end Chain
