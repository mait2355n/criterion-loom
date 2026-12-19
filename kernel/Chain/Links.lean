import Chain.Flow

/-!
依存する前提に名前を付ける。作業の式とは別に、原文から読んだ前提の一覧があれば、
式が実際に参照した前提と照合する。出所を共有した読み違いの検出までは含まない。
-/
namespace Chain.Links
open WorkVocabulary Chain.Flow
set_option autoImplicit false

structure Step where
  name : String
  op : Connective
  left : String
  right : String
  expected : Option (List String)
  deriving Repr

structure Row where
  name : String
  computed : Option Finding
  reads : List String
  reasons : List String
  invalid : List (String × String)
  expected : Option (List String)
  review : List String
  deriving Repr

def diff (a b : List String) : List String := a.filter (fun x => !(b.contains x))
def Row.missing (x : Row) := diff (x.expected.getD x.reads) x.reads
def Row.extra (x : Row) := diff x.reads (x.expected.getD x.reads)

def Row.disagrees (x : Row) : Bool :=
  !x.missing.isEmpty || !x.extra.isEmpty

/-- 存在する別の名前を参照していたら、途中の計算値を残して作業への利用を留める。 -/
def Row.value (x : Row) : Option Finding :=
  if x.invalid.isEmpty && x.review.isEmpty && !(x.disagrees) then x.computed else none

theorem eligible {x : Row} {v : Finding} (ok : x.value = some v) :
    x.computed = some v ∧ x.invalid = [] ∧ x.review = [] ∧ x.missing = [] ∧ x.extra = [] := by
  simp [Row.value,Row.disagrees] at ok
  grind

theorem diff_empty (a b : List String) :
    diff a b = [] ↔ ∀ i ∈ a, i ∈ b := by
  simp [diff,List.filter_eq_nil_iff]

theorem agreement {x : Row} {v : Finding} {xs : List String}
    (ok : x.value = some v) (expected : x.expected = some xs) :
    ∀ i, i ∈ x.reads ↔ i ∈ xs := by
  obtain ⟨_,_,_,m,e⟩ := eligible ok
  simp [Row.missing,Row.extra,expected,diff_empty] at m e
  exact fun i => ⟨e i,m i⟩

def Row.finish (r : Row) : Row :=
  if r.disagrees || !(r.invalid.isEmpty) then
    { r with review := (r.review ++ [r.name]).eraseDups }
  else r

theorem inherits (r : Row) (k : String) (h : k ∈ r.review) : k ∈ r.finish.review := by
  unfold Row.finish
  split <;> simp [h]

/-- 宣言のない名前も末尾の番号として予約し、正しい作業まで失わずに不備を返す。 -/
def names (facts : List (String × Finding)) (jobs : List Step) : List String :=
  (facts.map Prod.fst ++ jobs.map Step.name ++ jobs.flatMap (fun j => [j.left,j.right])).eraseDups

def compiled (labels : List String) (j : Step) : Job :=
  ⟨j.op,labels.idxOf j.left,labels.idxOf j.right⟩

def reviewOf (prev : List Row) (key : String) : List String :=
  ((prev.find? (·.name == key)).map Row.review).getD []

def report (labels : List String) (seen : List Row) (j : Step) (node : Node) : Row :=
  let name (n : Nat) := labels[n]?.getD ""
  let parents := (reviewOf seen j.left ++ reviewOf seen j.right).eraseDups
  let base : Row := ⟨j.name,node.value,node.reads.map name,node.reasons.map name,
                     node.invalid.map (fun x => (name x.1,name x.2)),j.expected,parents⟩
  base.finish

theorem prior_blocks (labels : List String) (prev : List Row) (j : Step) (node : Node)
    (reason : String) (h : reason ∈ reviewOf prev j.left ∨ reason ∈ reviewOf prev j.right) :
    reason ∈ (report labels prev j node).review := by
  apply inherits
  simpa using h

def analyze (facts : List (String × Finding)) (steps : List Step) : List Row :=
  let labels := names facts steps
  let nodes := Flow.analyze (facts.map Prod.snd) (steps.map (compiled labels))
  (steps.zip nodes).foldl (fun prev j => prev ++ [report labels prev j.1 j.2]) []

end Chain.Links
