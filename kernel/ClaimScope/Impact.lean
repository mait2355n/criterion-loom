import Std
import Lean.Data.Json

namespace Impact
open Lean

structure Row where
  id : String
  depends : List String
  roots : List String
  deriving FromJson, ToJson, DecidableEq, Repr

structure Result where
  id : String
  reasons : List String
  deriving FromJson, ToJson, DecidableEq, Repr

/-- Only declared predecessors contribute. Reason order is immaterial. -/
def collect (prior : List Result) (r : Row) : Result :=
  let deps := Std.HashSet.ofList r.depends
  let inherited := (prior.filter fun z => deps.contains z.id).flatMap Result.reasons
  ⟨r.id, (Std.HashSet.ofList (r.roots ++ inherited)).toList⟩

/-- The caller checks unique IDs and that each dependency occurs earlier. -/
def assess (rows : List Row) : List Result :=
  (rows.foldl (fun prior r => collect prior r :: prior) []).reverse

inductive Ordered : List Row → Prop where
  | nil : Ordered []
  | snoc {xs : List Row} (r : Row) (prev : Ordered xs)
      (fresh : r.id ∉ xs.map Row.id)
      (earlier : ∀ d ∈ r.depends, d ∈ xs.map Row.id) : Ordered (xs ++ [r])

def Root (rows : List Row) (src why : String) : Prop :=
  ∃ r ∈ rows, r.id = src ∧ why ∈ r.roots

def Edge (rows : List Row) (src dst : String) : Prop :=
  ∃ r ∈ rows, r.id = dst ∧ src ∈ r.depends

/-- A root affects its own row (zero steps) and any declared consumer downstream. -/
inductive Path (rows : List Row) (src : String) : String → Prop where
  | here : Path rows src src
  | step {u v : String} : Path rows src u → Edge rows u v → Path rows src v

def Reaches (rows : List Row) (dst why : String) : Prop :=
  ∃ src, Root rows src why ∧ Path rows src dst

def Reported (rows : List Row) (dst why : String) : Prop :=
  ∃ z ∈ assess rows, z.id = dst ∧ why ∈ z.reasons

variable {xs ys : List Row} {src dst why : String}

theorem assess_snoc (xs : List Row) (r : Row) :
    assess (xs ++ [r]) = assess xs ++ [collect (assess xs).reverse r] := by
  simp [assess]

theorem collect_nodup (prior : List Result) (r : Row) :
    (collect prior r).reasons.Nodup := by
  unfold collect
  apply List.Pairwise.imp _ Std.HashSet.distinct_toList
  intro a b h e
  simp [e] at h

theorem mem_collect (prior : List Result) (r : Row) (w : String) :
    w ∈ (collect prior r).reasons ↔
      w ∈ r.roots ∨ ∃ z ∈ prior, z.id ∈ r.depends ∧ w ∈ z.reasons := by
  simp [collect, Std.HashSet.mem_toList, Std.HashSet.mem_ofList, List.mem_flatMap, and_assoc]

theorem reported_snoc (xs : List Row) (r : Row) (d w : String) :
    Reported (xs ++ [r]) d w ↔ Reported xs d w ∨
      (r.id = d ∧ (w ∈ r.roots ∨ ∃ s ∈ r.depends, Reported xs s w)) := by
  unfold Reported
  rw [assess_snoc]
  constructor
  · rintro ⟨z, hz, he, hw⟩
    rcases List.mem_append.mp hz with hp | hn
    · exact .inl ⟨z, hp, he, hw⟩
    · obtain rfl := List.mem_singleton.mp hn
      refine .inr ⟨he, ?_⟩
      rcases (mem_collect _ _ _).mp hw with hw | ⟨y, hy, hd, hw⟩
      · exact .inl hw
      · exact .inr ⟨y.id, hd, y, List.mem_reverse.mp hy, rfl, hw⟩
  · rintro (⟨z, hz, he, hw⟩ | ⟨he, hw⟩)
    · exact ⟨z, List.mem_append_left _ hz, he, hw⟩
    · refine ⟨collect (assess xs).reverse r, by simp, he, (mem_collect _ _ _).mpr ?_⟩
      rcases hw with hw | ⟨_, hd, y, hy, rfl, hw⟩
      · exact .inl hw
      · exact .inr ⟨y, List.mem_reverse.mpr hy, hd, hw⟩

theorem Path.transport (path : Path xs src dst)
    (edges : ∀ u v, Edge xs u v → Edge ys u v) : Path ys src dst := by
  induction path with
  | here => exact .here
  | step _ e ih => exact .step ih (edges _ _ e)

theorem Reaches.extend (h : Reaches xs dst why) (r : Row) :
    Reaches (xs ++ [r]) dst why := by
  obtain ⟨s, ⟨a, ha, he, hw⟩, path⟩ := h
  refine ⟨s, ⟨a, List.mem_append_left _ ha, he, hw⟩, path.transport ?_⟩
  rintro u v ⟨b, hb, hv, hu⟩
  exact ⟨b, List.mem_append_left _ hb, hv, hu⟩

/-- No output reason can arise without a root and a path. -/
theorem sound (ok : Ordered xs) (h : Reported xs dst why) : Reaches xs dst why := by
  induction ok generalizing dst with
  | nil => simp [Reported, assess] at h
  | @snoc prev r _ _ _ ih =>
    rcases (reported_snoc _ _ _ _).mp h with old | ⟨rfl, new⟩
    · exact (ih old).extend r
    rcases new with own | ⟨s, hd, hs⟩
    · exact ⟨r.id, ⟨r, by simp, rfl, own⟩, .here⟩
    · obtain ⟨origin, root, path⟩ := (ih hs).extend r
      exact ⟨origin, root, .step path ⟨r, by simp, rfl, hd⟩⟩

theorem source_present (ok : Ordered xs) (e : Edge xs src dst) :
    src ∈ xs.map Row.id := by
  induction ok with
  | nil => simp [Edge] at e
  | snoc r _ _ earlier ih =>
    rw [List.map_append]
    apply List.mem_append_left
    obtain ⟨a, ha, he, hd⟩ := e
    rcases List.mem_append.mp ha with hp | hn
    · exact ih ⟨a, hp, he, hd⟩
    · obtain rfl := List.mem_singleton.mp hn
      exact earlier _ hd

theorem report_root (ok : Ordered xs) (h : Root xs src why) : Reported xs src why := by
  induction ok with
  | nil => simp [Root] at h
  | snoc r _ _ _ ih =>
    rw [reported_snoc]
    obtain ⟨a, ha, he, hw⟩ := h
    rcases List.mem_append.mp ha with hp | hn
    · exact .inl (ih ⟨a, hp, he, hw⟩)
    · obtain rfl := List.mem_singleton.mp hn
      exact .inr ⟨he, .inl hw⟩

theorem report_step (ok : Ordered xs) (e : Edge xs src dst) (h : Reported xs src why) :
    Reported xs dst why := by
  induction ok with
  | nil => simp [Edge] at e
  | @snoc prev r valid fresh earlier ih =>
    have old (present : src ∈ prev.map Row.id) : Reported prev src why := by
      rcases (reported_snoc _ _ _ _).mp h with hold | ⟨he, _⟩
      · exact hold
      · exact False.elim (fresh (he.symm ▸ present))
    rw [reported_snoc]
    obtain ⟨a, ha, he, hd⟩ := e
    rcases List.mem_append.mp ha with hp | hn
    · have priorEdge : Edge prev src dst := ⟨a, hp, he, hd⟩
      exact .inl (ih priorEdge (old (source_present valid priorEdge)))
    · obtain rfl := List.mem_singleton.mp hn
      exact .inr ⟨he, .inr ⟨src, hd, old (earlier _ hd)⟩⟩

/-- Every declared path carries its originating reason, with no depth limit. -/
theorem complete (ok : Ordered xs) (h : Reaches xs dst why) : Reported xs dst why := by
  obtain ⟨s, root, path⟩ := h
  induction path with
  | here => exact report_root ok root
  | step _ e ih => exact report_step ok e ih

theorem reported_iff (ok : Ordered xs) : Reported xs dst why ↔ Reaches xs dst why :=
  ⟨sound ok, complete ok⟩

theorem absent_iff (ok : Ordered xs) : ¬ Reported xs dst why ↔ ¬ Reaches xs dst why :=
  not_congr (reported_iff ok)

theorem assess_ids (ok : Ordered xs) : (assess xs).map Result.id = xs.map Row.id := by
  induction ok with
  | nil => rfl
  | snoc r _ _ _ ih =>
    rw [assess_snoc, List.map_append, ih, List.map_append]
    rfl

theorem distinct_ids (ok : Ordered xs) : ((assess xs).map Result.id).Nodup := by
  rw [assess_ids ok]
  induction ok with
  | nil => exact List.nodup_nil
  | snoc r _ fresh _ ih =>
    rw [List.map_append, List.nodup_append]
    refine ⟨ih, by simp, ?_⟩
    intro a ha b hb eq
    obtain rfl := List.mem_singleton.mp hb
    exact fresh (eq ▸ ha)

theorem distinct_reasons (ok : Ordered xs) {z : Result} (hz : z ∈ assess xs) :
    z.reasons.Nodup := by
  induction ok with
  | nil => simp [assess] at hz
  | snoc r _ _ _ ih =>
    rw [assess_snoc] at hz
    rcases List.mem_append.mp hz with old | new
    · exact ih old
    · obtain rfl := List.mem_singleton.mp new
      exact collect_nodup _ _

theorem unique_result {zs : List Result} (unique : (zs.map Result.id).Nodup)
    {x y : Result} (hx : x ∈ zs) (hy : y ∈ zs) (e : x.id = y.id) : x = y := by
  induction zs with
  | nil => simp at hx
  | cons z zs ih =>
    obtain ⟨absent, tail⟩ := List.nodup_cons.mp unique
    rcases List.mem_cons.mp hx with rfl | xt <;> rcases List.mem_cons.mp hy with rfl | yt
    · rfl
    · exact False.elim (absent (List.mem_map.mpr ⟨_, yt, e.symm⟩))
    · exact False.elim (absent (List.mem_map.mpr ⟨_, xt, e⟩))
    · exact ih tail xt yt

/-- Membership in each actual output row, not just some row with the same ID. -/
theorem reason_iff (ok : Ordered xs) {z : Result} (hz : z ∈ assess xs) :
    why ∈ z.reasons ↔ Reaches xs z.id why := by
  constructor
  · intro hw
    exact sound ok ⟨z, hz, rfl, hw⟩
  · intro reached
    obtain ⟨y, hy, e, hw⟩ := complete ok reached
    exact unique_result (distinct_ids ok) hy hz e ▸ hw

/-- For fixed edges, edits to roots outside the ancestry of dst have no effect. -/
theorem stable (old : Ordered xs) (new : Ordered ys)
    (edges : ∀ u v, Edge xs u v ↔ Edge ys u v)
    (roots : ∀ s, Path xs s dst → (Root xs s why ↔ Root ys s why)) :
    Reported xs dst why ↔ Reported ys dst why := by
  rw [reported_iff old, reported_iff new]
  constructor
  · rintro ⟨s, root, path⟩
    exact ⟨s, (roots s path).mp root, path.transport fun u v => (edges u v).mp⟩
  · rintro ⟨s, root, path⟩
    have p : Path xs s dst := path.transport fun u v => (edges u v).mpr
    exact ⟨s, (roots s p).mpr root, p⟩

/-- Removing this reason at one source still leaves all other sources effective. -/
theorem after_removal (valid : Ordered ys)
    (edges : ∀ u v, Edge xs u v ↔ Edge ys u v)
    (removed : ¬ Root ys src why)
    (others : ∀ s, s ≠ src → (Root xs s why ↔ Root ys s why)) :
    Reported ys dst why ↔ ∃ s, s ≠ src ∧ Root xs s why ∧ Path xs s dst := by
  rw [reported_iff valid]
  constructor
  · rintro ⟨s, root, path⟩
    have ne : s ≠ src := by
      intro eq
      exact removed (eq ▸ root)
    exact ⟨s, ne, (others s ne).mpr root, path.transport fun u v => (edges u v).mpr⟩
  · rintro ⟨s, ne, root, path⟩
    exact ⟨s, (others s ne).mp root, path.transport fun u v => (edges u v).mp⟩

end Impact
