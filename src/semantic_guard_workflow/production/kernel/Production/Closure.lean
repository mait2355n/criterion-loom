import Std

set_option autoImplicit false
set_option warningAsError true

namespace Production

/-- An edge goes from a source to its user. -/
abbrev Edge := String × String

/-- A path may have zero edges or extend a path by one supplied edge. -/
inductive Reachable (edges : List Edge) (start : String) : String → Prop
  | refl : Reachable edges start start
  | step {u v : String} : Reachable edges start u → (u, v) ∈ edges →
      Reachable edges start v

private def remaining (edges : List Edge) (front : List String) : List Edge :=
  edges.filter fun e => e.1 ∉ front

private def targets (edges : List Edge) (front : List String) : List String :=
  (edges.filter fun e => e.1 ∈ front).map Prod.snd

/-- Consume all outgoing edges of the current frontier at once. A vertex
    can occur again, but every recursive call discards at least one edge. -/
private def visit (edges : List Edge) (front : List String) : List String :=
  if _h : (remaining edges front).length < edges.length then
    front ++ visit (remaining edges front) (targets edges front)
  else front
termination_by edges.length

/-- The visited vertices form the least set containing the frontier and
    closed under following any of the given edges. -/
private structure VisitSpec (edges : List Edge) (front result : List String) : Prop where
  includes : front ⊆ result
  closed : ∀ {u v : String}, (u, v) ∈ edges → u ∈ result → v ∈ result
  least : ∀ (P : String → Prop), (∀ u ∈ front, P u) →
    (∀ {u v : String}, (u, v) ∈ edges → P u → P v) → ∀ v ∈ result, P v

private theorem visit_spec (edges : List Edge) (front : List String) :
    VisitSpec edges front (visit edges front) := by
  rw [visit]
  split
  · have ih := visit_spec (remaining edges front) (targets edges front)
    constructor
    · exact fun {_} hu => List.mem_append_left _ hu
    · intro u v he hu
      apply List.mem_append_right
      by_cases hf : u ∈ front
      · apply ih.includes
        exact List.mem_map.mpr ⟨(u, v), List.mem_filter.mpr ⟨he, by simp [hf]⟩, rfl⟩
      · exact ih.closed (List.mem_filter.mpr ⟨he, by simp [hf]⟩)
          ((List.mem_append.mp hu).resolve_left hf)
    · intro P hp hs v hv
      rcases List.mem_append.mp hv with hf | ht
      · exact hp v hf
      · refine ih.least P ?_ ?_ v ht
        · intro w hw
          obtain ⟨⟨x, y⟩, he, rfl⟩ := List.mem_map.mp hw
          have hm := List.mem_filter.mp he
          exact hs hm.1 (hp x (of_decide_eq_true hm.2))
        · exact fun he hx => hs (List.mem_filter.mp he).1 hx
  · rename_i h
    have heq : (remaining edges front).length = edges.length :=
      Nat.le_antisymm (List.length_filter_le _ _) (Nat.le_of_not_lt h)
    constructor
    · exact List.Subset.refl _
    · intro u v he hf
      have hne := List.length_filter_eq_length_iff.mp heq (u, v) he
      exact False.elim ((of_decide_eq_true hne) hf)
    · exact fun _ hp _ => hp
termination_by edges.length

/-- Unique reachable identifiers, including the start. Order is unspecified. -/
def closure (edges : List Edge) (start : String) : List String :=
  (Std.HashSet.ofList (visit edges [start])).toList

theorem mem_closure_iff {edges : List Edge} {start v : String} :
    v ∈ closure edges start ↔ Reachable edges start v := by
  have spec := visit_spec edges [start]
  simp only [closure, Std.HashSet.mem_toList, Std.HashSet.mem_ofList,
    List.contains_iff_mem]
  constructor
  · apply spec.least (Reachable edges start)
    · intro u hu
      obtain rfl := List.mem_singleton.mp hu
      exact .refl
    · exact fun he hp => .step hp he
  · intro h
    induction h with
    | refl => exact spec.includes (List.mem_singleton.mpr rfl)
    | step _ he ih => exact spec.closed he ih

theorem closure_nodup (edges : List Edge) (start : String) :
    (closure edges start).Nodup := by
  exact Std.HashSet.distinct_toList.imp (by intro x y h; simpa using h)

theorem closure_mono {edges more : List Edge} (h : edges ⊆ more) (start : String) :
    closure edges start ⊆ closure more start := by
  intro v hv
  rw [mem_closure_iff] at hv ⊢
  induction hv with
  | refl => exact .refl
  | step _ he ih => exact .step ih (h he)

end Production
