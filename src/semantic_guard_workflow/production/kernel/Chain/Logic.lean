import Std

set_option autoImplicit false
set_option warningAsError true

namespace Chain

abbrev Output (n : Nat) := Fin n → Bool

variable {n : Nat}

private def prepend (b : Bool) (xs : Output n) : Output (n + 1) :=
  Fin.cases (motive := fun _ => Bool) b xs

/-- All assignments in lexicographic order, false before true. -/
def assignments : (n : Nat) → List (Output n)
  | 0 => [Fin.elim0]
  | n + 1 =>
    let rest := assignments n
    rest.map (prepend false) ++ rest.map (prepend true)

theorem assignments_zero : assignments 0 = [Fin.elim0] := rfl

theorem assignments_length (n : Nat) : (assignments n).length = 2 ^ n := by
  induction n with
  | zero => rfl
  | succ n ih => simp only [assignments, List.length_append, List.length_map,
      ih, Nat.pow_succ, Nat.mul_two]

theorem mem_assignments (x : Output n) : x ∈ assignments n := by
  induction n with
  | zero =>
    exact List.mem_singleton.mpr (funext fun i => Fin.elim0 i)
  | succ n ih =>
    let tail : Output n := fun i => x i.succ
    have recover : prepend (x 0) tail = x := by
      funext i
      cases i using Fin.cases <;> rfl
    rw [assignments, List.mem_append]
    cases h : x 0 with
    | false => exact .inl (List.mem_map.mpr ⟨tail, ih tail, h ▸ recover⟩)
    | true => exact .inr (List.mem_map.mpr ⟨tail, ih tail, h ▸ recover⟩)

theorem assignments_nodup (n : Nat) : (assignments n).Nodup := by
  induction n with
  | zero => simp [assignments]
  | succ n ih =>
    have distinct (b : Bool) : ((assignments n).map (prepend b)).Nodup := by
      apply List.Pairwise.map (prepend b) _ ih
      intro x y hxy heq
      exact hxy (funext fun i => congrFun heq i.succ)
    rw [assignments, List.nodup_append]
    refine ⟨distinct false, distinct true, ?_⟩
    intro x hx y hy heq
    obtain ⟨s, _, rfl⟩ := List.mem_map.mp hx
    obtain ⟨t, _, rfl⟩ := List.mem_map.mp hy
    exact Bool.false_ne_true (congrFun heq 0)

/-- A satisfying assignment, if any. -/
def witness (p : Output n → Bool) : Option (Output n) :=
  (assignments n).find? p

/-- A model of the premise that violates the conclusion, if any. -/
def counterexample (strong weak : Output n → Bool) : Option (Output n) :=
  witness fun x => strong x && !weak x

theorem witness_some (p : Output n → Bool) {x : Output n}
    (h : witness p = some x) : p x = true :=
  List.find?_some h

theorem witness_none_iff (p : Output n → Bool) :
    witness p = none ↔ ∀ x, p x = false := by
  simp only [witness, List.find?_eq_none, mem_assignments, true_implies, Bool.not_eq_true]

theorem counterexample_some (p q : Output n → Bool) {x : Output n}
    (h : counterexample p q = some x) : p x = true ∧ q x = false := by
  simpa only [Bool.and_eq_true, Bool.not_eq_true'] using
    witness_some (fun y => p y && !q y) h

/-- This also holds for an impossible premise. Check its witness separately. -/
theorem counterexample_none_iff (p q : Output n → Bool) :
    counterexample p q = none ↔ ∀ x, p x = true → q x = true := by
  simp only [counterexample, witness_none_iff, Bool.and_eq_false_imp, Bool.not_eq_false']

end Chain
