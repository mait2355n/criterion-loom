import WorkVocabulary.Use

/-!
先行する判断から次の作業を判断する。観測と結果を参照する番号は0始まり。
作業順が循環していたり、参照先が存在しない時は、その仕事と参照する後続に不備を伝える。
入力の不備と、正しい式を評価した結果の「根拠がない」は別に扱う。
-/
namespace Chain.Flow
open WorkVocabulary
set_option autoImplicit false

inductive Connective where
  | both | either
  deriving Repr, DecidableEq

def Connective.apply (op : Connective) (a b : Finding) : Finding :=
  match op with
  | .both => a.both b
  | .either => a.either b

structure Job where
  op : Connective
  left : Nat
  right : Nat
  deriving Repr, DecidableEq

/-- 途中の結果。読んだ観測番号、誤った参照元と参照先を残す。 -/
structure Node where
  value : Option Finding
  reads : List Nat
  reasons : List Nat
  invalid : List (Nat × Nat)
  deriving Repr, DecidableEq

def Node.source (k : Nat) (x : Finding) : Node := ⟨some x,[k],[k],[]⟩
def Node.bad (row ref : Nat) : Node := ⟨none,[],[],[(row,ref)]⟩

def Node.combine (op : Connective) (a b : Node) : Node :=
  let value := do let x ← a.value; let y ← b.value; pure (op.apply x y)
  -- 同じ判定に寄与した先行結果だけを理由に数える。参照履歴は別に保持。
  let why := (if a.value = value then a.reasons else []) ++
             (if b.value = value then b.reasons else [])
  ⟨value,(a.reads ++ b.reads).eraseDups,why.eraseDups,(a.invalid ++ b.invalid).eraseDups⟩

theorem Node.reads_iff (op : Connective) (a b : Node) (k : Nat) :
    k ∈ (combine op a b).reads ↔ k ∈ a.reads ∨ k ∈ b.reads := by
  simp [combine]

theorem Node.invalid_iff (op : Connective) (a b : Node) (k : Nat × Nat) :
    k ∈ (combine op a b).invalid ↔ k ∈ a.invalid ∨ k ∈ b.invalid := by
  simp [combine]

theorem Node.unbound (op : Connective) (a b : Node) :
    (combine op a b).value = none ↔ a.value = none ∨ b.value = none := by
  cases ha : a.value <;> cases hb : b.value <;> simp [combine,ha,hb]

/-- 記録済みの依存先のうち一つが違えば再照合の候補となる。結果まで違うかは再計算する。 -/
def Node.affected (a : Node) (changed : List Nat) : Bool :=
  a.reads.any changed.contains

def fetch (prior : List Node) (i : Nat) : Node :=
  prior[i]?.getD (.bad prior.length i)

def step (prior : List Node) (j : Job) : Node :=
  .combine j.op (fetch prior j.left) (fetch prior j.right)

def sources (n : Nat) (f : Nat → Finding) : List Node :=
  (List.range n).map fun i => .source i (f i)

/-- 各作業は一回だけ評価する。途中の式の展開やすべての経路の列挙は要らない。 -/
def execute (prior : List Node) : List Job → List Node
  | [] => []
  | j::js =>
    let now := step prior j
    now :: execute (prior ++ [now]) js

def run (n : Nat) (jobs : List Job) (f : Nat → Finding) : List Node :=
  execute (sources n f) jobs

def analyze (facts : List Finding) (jobs : List Job) : List Node :=
  run facts.length jobs (fun i => facts[i]?.getD .missing)

theorem count (prior : List Node) (jobs : List Job) :
    (execute prior jobs).length = jobs.length := by
  induction jobs generalizing prior <;> simp_all [execute]

/-- 観測の値以外が同一の二つの実行を比べる。 -/
structure Related (f g : Nat → Finding) (a b : Node) : Prop where
  reads : a.reads = b.reads
  invalid : a.invalid = b.invalid
  agree : (∀ i ∈ a.reads, f i = g i) → a.value = b.value

variable {f g : Nat → Finding} {a b x y : Node}

theorem related_bad (row ref : Nat) : Related f g (.bad row ref) (.bad row ref) :=
  ⟨rfl,rfl,fun _ => rfl⟩

theorem Related.merge (op : Connective) (left : Related f g a b) (right : Related f g x y) :
    Related f g (.combine op a x) (.combine op b y) := by
  constructor
  · simp only [Node.combine,left.reads,right.reads]
  · simp only [Node.combine,left.invalid,right.invalid]
  · intro h
    have l := left.agree fun i hi => h i ((Node.reads_iff _ _ _ _).mpr (.inl hi))
    have r := right.agree fun i hi => h i ((Node.reads_iff _ _ _ _).mpr (.inr hi))
    simp only [Node.combine,l,r]

inductive PairwiseAt (r : Node → Node → Prop) : List Node → List Node → Prop where
  | nil : PairwiseAt r [] []
  | cons {x y xs ys} : r x y → PairwiseAt r xs ys → PairwiseAt r (x::xs) (y::ys)

theorem PairwiseAt.length_eq {r : Node → Node → Prop} {xs ys : List Node}
    (h : PairwiseAt r xs ys) : xs.length = ys.length := by
  induction h <;> simp_all

theorem PairwiseAt.append {r : Node → Node → Prop} {xs ys zs ws : List Node}
    (h : PairwiseAt r xs ys) (rest : PairwiseAt r zs ws) : PairwiseAt r (xs ++ zs) (ys ++ ws) := by
  induction h with
  | nil => exact rest
  | cons h _ ih => exact .cons h ih

theorem same_sources (n : Nat) :
    PairwiseAt (Related f g) (sources n f) (sources n g) := by
  unfold sources
  generalize List.range n = is
  induction is with
  | nil => exact .nil
  | cons i is ih =>
    apply PairwiseAt.cons _ ih
    refine ⟨rfl,rfl,fun h => ?_⟩
    exact congrArg some (h i (by simp [Node.source]))

theorem same_lookup {xs ys : List Node} (h : PairwiseAt (Related f g) xs ys)
    (i : Nat) : Related f g (fetch xs i) (fetch ys i) := by
  have aux (row : Nat) : Related f g (xs[i]?.getD (.bad row i)) (ys[i]?.getD (.bad row i)) := by
    suffices general : ∀ k ref, Related f g (xs[k]?.getD (.bad row ref)) (ys[k]?.getD (.bad row ref)) from
      general i i
    induction h with
    | nil => intro k ref; exact related_bad _ _
    | cons head _ ih =>
      intro k ref
      cases k with
      | zero => exact head
      | succ n => exact ih n ref
  unfold fetch
  rw [← h.length_eq]
  exact aux _

theorem replay_related {xs ys : List Node} (h : PairwiseAt (Related f g) xs ys)
    (jobs : List Job) : PairwiseAt (Related f g) (execute xs jobs) (execute ys jobs) := by
  induction jobs generalizing xs ys with
  | nil => exact .nil
  | cons j js ih =>
    have now : Related f g (step xs j) (step ys j) :=
      Related.merge _ (same_lookup h _) (same_lookup h _)
    exact .cons now (ih (h.append (.cons now .nil)))

theorem locality (n : Nat) (jobs : List Job) (i : Nat) (f g : Nat → Finding)
    (unchanged : ∀ k ∈ (fetch (run n jobs f) i).reads, f k = g k) :
    (fetch (run n jobs f) i).value = (fetch (run n jobs g) i).value :=
  (same_lookup (replay_related (same_sources n) jobs) i).agree unchanged

theorem changed_source (n : Nat) (jobs : List Job) (i : Nat) (f g : Nat → Finding)
    (changed : (fetch (run n jobs f) i).value ≠ (fetch (run n jobs g) i).value) :
    ∃ k ∈ (fetch (run n jobs f) i).reads, f k ≠ g k := by
  apply Classical.byContradiction
  intro absent
  apply changed
  apply locality
  intro k hk
  apply Classical.byContradiction
  intro diff
  exact absent ⟨k,hk,diff⟩


/-- 結果が変わらなくても、相談や訂正に戻るべき観測が変わる場合がある。 -/
inductive Impact where
  | different | otherReasons | unchanged | unrelated | malformed
  deriving Repr, DecidableEq

def compare (changed : List Nat) (before after : Node) : Impact :=
  if before.value.isNone || after.value.isNone then .malformed
  else if before.value ≠ after.value then .different
  else if before.reasons ≠ after.reasons then .otherReasons
  else if before.affected changed then .unchanged
  else .unrelated

/-- 理由として返す番号は実際に読み、かつ結論と同種の根拠を与えた入力に限る。 -/
def Justified (f : Nat → Finding) (a : Node) : Prop :=
  ∀ i ∈ a.reasons, i ∈ a.reads ∧ a.value = some (f i)

theorem Justified.merge (op : Connective) (ha : Justified f a) (hb : Justified f b) :
    Justified f (a.combine op b) := by
  intro i h
  change i ∈ ((if a.value = (a.combine op b).value then a.reasons else []) ++
    (if b.value = (a.combine op b).value then b.reasons else [])).eraseDups at h
  rw [List.mem_eraseDups,List.mem_append] at h
  rw [Node.reads_iff]
  rcases h with l|r
  · split at l
    next e => exact ⟨.inl (ha _ l).1,e.symm.trans (ha _ l).2⟩
    next => simp at l
  · split at r
    next e => exact ⟨.inr (hb _ r).1,e.symm.trans (hb _ r).2⟩
    next => simp at r

theorem justified_fetch {xs : List Node} (h : ∀ z ∈ xs, Justified f z) (i : Nat) :
    Justified f (fetch xs i) := by
  unfold fetch
  cases hi : xs[i]? with
  | none => simp [Justified,Node.bad]
  | some z => exact h z (List.mem_of_getElem? hi)

theorem justified_execute {xs : List Node} (h : ∀ z ∈ xs, Justified f z) (js : List Job) :
    ∀ z ∈ execute xs js, Justified f z := by
  induction js generalizing xs with
  | nil => simp [execute]
  | cons j js ih =>
    have here : Justified f (step xs j) :=
      Justified.merge _ (justified_fetch h _) (justified_fetch h _)
    simp only [execute,List.forall_mem_cons]
    refine ⟨here,ih ?_⟩
    intro z hz
    rcases List.mem_append.mp hz with prior | last
    · exact h z prior
    · have e := List.mem_singleton.mp last
      exact e.symm ▸ here

theorem justified (n : Nat) (js : List Job) (f : Nat → Finding) :
    ∀ z ∈ run n js f, Justified f z := by
  apply justified_execute
  intro z h
  obtain ⟨k,_,rfl⟩ := List.mem_map.mp h
  simp [Justified,Node.source]

end Chain.Flow
