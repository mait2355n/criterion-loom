import Chain.Run
namespace Chain
open WorkVocabulary
set_option autoImplicit false

/-!
別に固定した期待と照合する。検査対象から期待を自動で書き起こさない。
一致しても、二つの読みが共通して誤る可能性と、人間による採否は残る。
-/
variable {I R : Type} {n : Nat}

/-- ある入力に対して、どの行が必要かを別に定めた試験。 -/
structure Challenge (I R : Type) where
  input : I
  expected : R

/-- 実装側と別の側から与える対応表。技術的な再照合用。 -/
structure ReferenceCheck (I R : Type) (n : Nat) where
  expected : Binding I n
  runNote : Provenance
  examNote : Provenance
  read : I → R → Output n
  tests : List (Challenge I R)

inductive Discrepancy where
  | main (e : ErrorAt)
  | otherBinding | otherRunNote | otherExamNote
  | otherReading (field : Nat) | noControl | testFailed (index : Nat)
  deriving Repr, DecidableEq

variable [DecidableEq I] [DecidableEq R]

def ReferenceCheck.mismatches (ref : ReferenceCheck I R n) (p : Plan I R n) (x : R) :
    List (Fin n) :=
  (List.finRange n).filter fun k => ref.read p.input x k != p.program.observe p.input x k

def ReferenceCheck.test (ref : ReferenceCheck I R n) (p : Plan I R n) : List Nat :=
  ref.tests.zipIdx.filterMap fun (t,k) =>
    if p.program.domain t.input && decide (p.program.build t.input = t.expected)
    then none else some k

def ReferenceCheck.compare (ref : ReferenceCheck I R n) (p : Plan I R n) (r : Record I R n)
    (e : Exam I R n) : List Discrepancy :=
  (p.review (some r) (some e)).map .main ++
  broken .otherBinding (decide (p.bind = ref.expected)) ++
  broken .otherRunNote (decide (r.execution.record = ref.runNote)) ++
  broken .otherExamNote (decide (e.inspection.record = ref.examNote)) ++
  (ref.mismatches p r.actual).map (fun k => .otherReading k.val) ++
  broken .noControl (!ref.tests.isEmpty) ++
  (ref.test p).map .testFailed

theorem ReferenceCheck.same_reading (ref : ReferenceCheck I R n) (p : Plan I R n)
    (r : Record I R n) (e : Exam I R n) (ok : ref.compare p r e = []) :
    ref.read p.input r.actual = p.program.observe p.input r.actual := by
  simp only [compare,List.append_eq_nil_iff,List.map_eq_nil_iff] at ok
  have equal := ok.1.1.2
  funext k
  by_cases h : ref.read p.input r.actual k = p.program.observe p.input r.actual k
  · exact h
  · have member : k ∈ ref.mismatches p r.actual := by simp [mismatches,h]
    simp [equal] at member

theorem ReferenceCheck.confirmed (ref : ReferenceCheck I R n) (p : Plan I R n)
    (r : Record I R n) (e : Exam I R n) (ok : ref.compare p r e = []) :
    (contract p.statements).request (ref.read p.input r.actual) = true ∧
      r.execution.record = ref.runNote ∧ e.inspection.record = ref.examNote ∧
      p.bind = ref.expected ∧ ref.tests ≠ [] := by
  have met := ref.same_reading p r e ok
  simp only [compare,List.append_eq_nil_iff,List.map_eq_nil_iff,broken_empty,decide_eq_true_eq] at ok
  rcases ok with ⟨⟨⟨⟨⟨⟨clear,b⟩,rx⟩,ex⟩,_⟩,nonempty⟩,_⟩
  refine ⟨?_,rx,ex,b,by simpa using nonempty⟩
  have h := p.checked_meets_request _ _ clear
  obtain ⟨a,i,ha,hi,_,_,_,same,_⟩ := p.review_has_run _ _ clear
  cases Option.some.inj ha
  rw [met,same]
  exact h.2

/-- 同じ発言への独立の読みとの比較。合意や採用の追加操作ではない。 -/
inductive Agreement where
  | matched | missing | ambiguous | mismatch
  deriving Repr, DecidableEq

def interpretations (a : DecisionEvent) (other : List DecisionEvent) : Agreement :=
  match other.filter (fun x => decide (x.origin.passage = a.origin.passage)) with
  | [] => .missing
  | [b] =>
    if a.author = b.author ∧ a.matter = b.matter ∧ a.act = b.act ∧ a.time = b.time ∧
        a.origin.voice = b.origin.voice then .matched else .mismatch
  | _ => .ambiguous

end Chain
