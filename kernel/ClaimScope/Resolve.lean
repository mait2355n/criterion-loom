import Std
import Lean.Data.Json

/-! Resolution of the target of one claim. The caller supplies authority,
    completeness and identifiers. No effect is authorized or applied here. -/
namespace Resolve
open Lean
set_option autoImplicit false

structure Input where
  allowed : Bool
  complete : Bool
  candidates : List String
  deriving DecidableEq, Repr, FromJson, ToJson

structure Output where
  state : String
  chosen : Option String
  held : List String
  deriving DecidableEq, Repr, FromJson, ToJson

/-- Count the original occurrences. Deduplicate only the held list. -/
def resolve (x : Input) : Output :=
  match x.allowed, x.complete, x.candidates with
  | false, _, _ => ⟨"ignored", none, []⟩
  | true, true, [] => ⟨"missing", none, []⟩
  | true, true, [id] => ⟨"resolved", some id, []⟩
  | true, _, cs => ⟨"uncertain", none, cs.eraseDups⟩

/-- Independent contract for the four states and both data fields. -/
structure Specification (x : Input) (r : Output) : Prop where
  ignored : r.state = "ignored" ↔ x.allowed = false
  missing : r.state = "missing" ↔
    x.allowed = true ∧ x.complete = true ∧ x.candidates = []
  resolved : r.state = "resolved" ↔
    x.allowed = true ∧ x.complete = true ∧ x.candidates.length = 1
  uncertain : r.state = "uncertain" ↔
    x.allowed = true ∧ (x.complete = false ∨ 2 ≤ x.candidates.length)
  chosen : ∀ id, r.chosen = some id ↔
    x.allowed = true ∧ x.complete = true ∧ x.candidates = [id]
  held : r.held = if r.state = "uncertain" then x.candidates.eraseDups else []

theorem specification (x : Input) : Specification x (resolve x) := by
  rcases x with ⟨a, b, _ | ⟨i, _ | ⟨j, cs⟩⟩⟩ <;> cases a <;> cases b <;>
    constructor <;> simp [resolve]

theorem chosen_iff (x : Input) (id : String) :
    (resolve x).chosen = some id ↔
      x.allowed = true ∧ x.complete = true ∧ x.candidates = [id] :=
  (specification x).chosen id

theorem resolved_iff (x : Input) :
    (resolve x).state = "resolved" ↔
      x.allowed = true ∧ x.complete = true ∧ x.candidates.length = 1 :=
  (specification x).resolved

theorem held_iff (x : Input) (id : String) :
    id ∈ (resolve x).held ↔ (resolve x).state = "uncertain" ∧ id ∈ x.candidates := by
  rw [(specification x).held]
  split <;> simp_all [List.mem_eraseDups]

private theorem distinct (cs : List String) : cs.eraseDups.Nodup := by
  match cs with
  | [] => simp
  | id :: rest =>
    rw [List.eraseDups_cons, List.nodup_cons]
    exact ⟨by simp [List.mem_eraseDups], distinct (rest.filter fun x => !(x == id))⟩
termination_by cs.length
decreasing_by
  exact Nat.lt_succ_of_le (List.length_filter_le _ _)

theorem held_nodup (x : Input) : (resolve x).held.Nodup := by
  rw [(specification x).held]
  split
  · exact distinct _
  · simp

theorem first_occurrence (x : Input) (pre post : List String) (id : String)
    (pending : (resolve x).state = "uncertain")
    (line : x.candidates = pre ++ id :: post) (fresh : id ∉ pre) :
    (pre.eraseDups ++ [id]).IsPrefix (resolve x).held := by
  rw [(specification x).held, ite_eq_left pending, line, List.eraseDups_append]
  simp [List.removeAll, fresh, List.eraseDups_cons, List.IsPrefix]

/-- A permutation may change display order, not the state, choice or held set. -/
theorem permutation (a b : Bool) (xs ys : List String) (h : xs.Perm ys) :
    let l := resolve ⟨a, b, xs⟩
    let r := resolve ⟨a, b, ys⟩
    l.state = r.state ∧ l.chosen = r.chosen ∧ l.held.Perm r.held := by
  have labels : (resolve ⟨a, b, xs⟩).state = (resolve ⟨a, b, ys⟩).state ∧
                (resolve ⟨a, b, xs⟩).chosen = (resolve ⟨a, b, ys⟩).chosen := by
    rcases xs with _ | ⟨i, _ | ⟨j, rest⟩⟩
    · rw [h.symm.eq_nil]
      exact ⟨rfl, rfl⟩
    · rw [h.symm.eq_singleton]
      exact ⟨rfl, rfl⟩
    · have len := h.length_eq
      rcases ys with _ | ⟨k, _ | ⟨l, tail⟩⟩ <;> simp at len
      cases a <;> cases b <;> exact ⟨rfl, rfl⟩
  refine ⟨labels.1, labels.2,
    (List.perm_ext_iff_of_nodup (held_nodup _) (held_nodup _)).mpr ?_⟩
  intro id
  rw [held_iff, held_iff, labels.1]
  exact and_congr_right' h.mem_iff

/-- One declaration suffices only after the search is complete. -/
theorem incomplete (cs : List String) :
    resolve ⟨true, false, cs⟩ = ⟨"uncertain", none, cs.eraseDups⟩ := rfl

theorem ignored (b : Bool) (cs : List String) :
    resolve ⟨false, b, cs⟩ = ⟨"ignored", none, []⟩ := rfl

theorem duplicate_cannot_resolve (id : String) :
    resolve ⟨true, true, [id, id]⟩ = ⟨"uncertain", none, [id]⟩ := by
  simp [resolve, List.eraseDups_cons]

/-- Do not feed a held list back into the resolver as the original evidence. -/
theorem replaying_held_loses_multiplicity (id : String) :
    let first := resolve ⟨true, true, [id, id]⟩
    first.chosen = none ∧ (resolve ⟨true, true, first.held⟩).chosen = some id := by
  simp [resolve, List.eraseDups_cons]

end Resolve
