import Production.Evidence

namespace Production
set_option autoImplicit false

/-- Each axis of a single statement has opaque, caller-interpreted values. The kernel checks
    their correspondence. It never infers that the reading is faithful to the source. -/
structure Axis where
  key : String
  before : IDs
  after : IDs

def Axis.dropped (x : Axis) := difference x.before x.after
def Axis.added (x : Axis) := difference x.after x.before
def Axis.unchanged (x : Axis) : Bool := x.dropped.isEmpty && x.added.isEmpty

theorem difference_empty (a b : IDs) : difference a b = [] ↔ a ⊆ b := by
  simp [difference,List.filter_eq_nil_iff,List.subset_def]

theorem Axis.unchanged_iff (x : Axis) :
    x.unchanged = true ↔ ∀ k, k ∈ x.before ↔ k ∈ x.after := by
  simp only [unchanged,dropped,added,Bool.and_eq_true,List.isEmpty_iff,difference_empty,List.subset_def]
  grind

def changedKeys (xs : List Axis) : IDs :=
  (xs.filter (fun x => !x.unchanged)).map Axis.key

theorem changedKeys_empty (xs : List Axis) :
    changedKeys xs = [] ↔ ∀ x ∈ xs, ∀ k, k ∈ x.before ↔ k ∈ x.after := by
  simp [changedKeys,List.filter_eq_nil_iff,Axis.unchanged_iff]

end Production
