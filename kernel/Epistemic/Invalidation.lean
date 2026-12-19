import Std
import Lean.Data.Json
import Production.Closure

/-! Conservative reverse-dependency invalidation built directly on the
    proven graph-closure definitions in `Production.Closure`. -/

namespace Epistemic.Invalidation
open Lean
set_option autoImplicit false

/-- All targets transitively reachable from any node in `changed` along `edges`. -/
def invalidated (edges : List Production.Edge) (changed : List String) : List String :=
  (Std.HashSet.ofList (changed.flatMap (Production.closure edges))).toList

theorem mem_invalidated_iff {edges : List Production.Edge} {changed : List String} {v : String} :
    v ∈ invalidated edges changed ↔ ∃ s ∈ changed, Production.Reachable edges s v := by
  simp only [invalidated, Std.HashSet.mem_toList, Std.HashSet.mem_ofList,
    List.contains_iff_mem, List.mem_flatMap, Production.mem_closure_iff]

theorem changed_mem_invalidated (edges : List Production.Edge) (changed : List String)
    (s : String) (hs : s ∈ changed) :
    s ∈ invalidated edges changed := by
  rw [mem_invalidated_iff]
  exact ⟨s, hs, Production.Reachable.refl⟩

theorem reachable_from_changed_invalidated (edges : List Production.Edge) (changed : List String)
    (s v : String) (hs : s ∈ changed) (hr : Production.Reachable edges s v) :
    v ∈ invalidated edges changed := by
  rw [mem_invalidated_iff]
  exact ⟨s, hs, hr⟩

theorem invalidated_nodup (edges : List Production.Edge) (changed : List String) :
    (invalidated edges changed).Nodup := by
  exact Std.HashSet.distinct_toList.imp (by intro x y h; simpa using h)

theorem invalidated_mono {edges more : List Production.Edge} (h : edges ⊆ more)
    (changed : List String) :
    invalidated edges changed ⊆ invalidated more changed := by
  intro v hv
  rw [mem_invalidated_iff] at hv ⊢
  obtain ⟨s, hs, hr⟩ := hv
  exact ⟨s, hs, (Production.mem_closure_iff).mp (Production.closure_mono h s ((Production.mem_closure_iff).mpr hr))⟩

def invalidationJson (q : Json) : Except String Json := do
  let edges ← q.getObjValAs? (List Production.Edge) "edges"
  let changed ← q.getObjValAs? (List String) "changed"
  let targets := (invalidated edges changed).mergeSort
  return Json.mkObj [
    ("changed", toJson changed),
    ("invalidated", toJson targets)
  ]

end Epistemic.Invalidation
