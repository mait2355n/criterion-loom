import Production.Closure

/-!
Only registered origins and supplied observations are in scope.
Disjoint ancestry does not state that a claim is true.
-/
namespace Production
set_option autoImplicit false
abbrev IDs := List String

def intersect (a b : IDs) : IDs := a.filter (fun k => k ∈ b)
def difference (a b : IDs) : IDs := a.filter (fun k => k ∉ b)

theorem intersection (a b : IDs) (k : String) :
    k ∈ intersect a b ↔ k ∈ a ∧ k ∈ b := by simp [intersect]

theorem separated (a b : IDs) : intersect a b = [] ↔ ∀ k ∈ a, k ∉ b := by
  simp [intersect,List.filter_eq_nil_iff]

/-- Edges point from a document to its parents. Only explicitly stated roots count. -/
structure Register where
  parents : List Edge
  roots : IDs
  unknown : IDs

structure Trace where
  id : String
  nodes : IDs
  roots : IDs
  unknown : IDs
  cycles : IDs
  deriving Repr

/-- Nodes that lie on a nonempty cycle. The table caches previously computed closures. -/
def cyclic (edges : List Edge) (table : List (String × IDs)) : IDs :=
  table.filterMap fun (key,_) =>
    if edges.any (fun e => e.1 == key &&
        ((table.lookup e.2).getD []).contains key) then some key else none

def trace (reg : Register) (cycles : IDs) (key : String) : Trace :=
  let nodes := closure reg.parents key
  ⟨key,nodes,intersect reg.roots nodes,intersect reg.unknown nodes,intersect cycles nodes⟩

def Trace.complete (t : Trace) : Bool :=
  !t.roots.isEmpty && t.unknown.isEmpty && t.cycles.isEmpty

theorem registered_root (r : Register) (cy : IDs) (key k : String) :
    k ∈ (trace r cy key).roots ↔ k ∈ r.roots ∧ Reachable r.parents key k := by
  simp [trace,intersection,mem_closure_iff]

inductive Relation where
  | shared | disjoint | unknown
  deriving DecidableEq, Repr

/-- Only known common roots count here. Missing parents and cycles remain visible separately. -/
def relation (a b : Trace) : Relation :=
  if !(intersect a.roots b.roots).isEmpty then .shared
  else if a.complete && b.complete then .disjoint else .unknown

theorem shared_iff (a b : Trace) :
    relation a b = .shared ↔ ∃ k ∈ a.roots, k ∈ b.roots := by
  have h : relation a b = .shared ↔ intersect a.roots b.roots ≠ [] := by
    unfold relation
    split <;> simp_all <;> split <;> simp
  rw [h, ne_eq, separated]
  simp

theorem declared_common_root (r : Register) (cy : IDs) (x y : String) :
    relation (trace r cy x) (trace r cy y) = .shared ↔
    ∃ k, k ∈ r.roots ∧ Reachable r.parents x k ∧ Reachable r.parents y k := by
  simp only [shared_iff,registered_root]
  grind

theorem disjoint_needs_complete (a b : Trace) (ok : relation a b = .disjoint) :
    a.complete = true ∧ b.complete = true ∧ ∀ k ∈ a.roots, k ∉ b.roots := by
  unfold relation at ok
  split at ok
  · contradiction
  next h =>
    split at ok
    · rename_i clean
      simp [separated] at h
      simp [Bool.and_eq_true] at clean
      exact ⟨clean.1,clean.2,h⟩
    · contradiction

/-- Uses go in the other direction. Seeds are changed premises.
The extra edges come from an independent observation, not from the declarations. -/
def downstream (edges : List Edge) (seeds : IDs) : IDs :=
  (seeds.flatMap (closure edges)).eraseDups

theorem downstream_iff (edges : List Edge) (seeds : IDs) (v : String) :
    v ∈ downstream edges seeds ↔ ∃ k ∈ seeds, Reachable edges k v := by
  simp [downstream,mem_closure_iff]

theorem no_shrink (declared observed : List Edge) (seeds : IDs) :
    downstream declared seeds ⊆ downstream (declared ++ observed) seeds := by
  intro v hp
  simp [downstream] at hp ⊢
  obtain ⟨x,a,b⟩ := hp
  exact ⟨x,a,closure_mono (by simp) x b⟩

def missing (declared observed : List Edge) : List Edge :=
  observed.filter fun e => e ∉ declared

theorem missing_iff (d o : List Edge) (e : Edge) :
    e ∈ missing d o ↔ e ∈ o ∧ e ∉ d := by
  simp [missing]

/-- No known cause is dropped when extra observations become available. -/
theorem new_path_uses_gap (d o : List Edge) (starts : IDs) (v : String)
    (new : v ∈ downstream (d ++ o) starts) (absent : v ∉ downstream d starts) :
    ∃ e ∈ missing d o, e.1 ∈ downstream d starts ∧ Reachable (d ++ o) e.2 v := by
  obtain ⟨k,hk,h⟩ := (downstream_iff _ _ _).mp new
  clear new
  induction h with
  | refl =>
    exact False.elim (absent ((downstream_iff _ _ _).mpr ⟨k,hk,.refl⟩))
  | @step u v _ edge ih =>
    by_cases prev : u ∈ downstream d starts
    · have outside : (u,v) ∉ d := by
        intro used
        obtain ⟨s,hs,path⟩ := (downstream_iff _ _ _).mp prev
        exact absent ((downstream_iff _ _ _).mpr ⟨s,hs,.step path used⟩)
      have obs := (List.mem_append.mp edge).resolve_left outside
      exact ⟨(u,v),(missing_iff _ _ _).mpr ⟨obs,outside⟩,prev,.refl⟩
    · obtain ⟨e,he,pr,path⟩ := ih prev
      exact ⟨e,he,pr,.step path edge⟩

end Production
