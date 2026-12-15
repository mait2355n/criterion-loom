import Std

set_option autoImplicit false

namespace WorkVocabulary

/-- 資料に肯定・否定の記載がそれぞれあるか。記載の真偽や採否は扱わない。 -/
inductive Support where
  | missing
  | positive
  | negative
  | conflict
  deriving Repr, DecidableEq, BEq, Inhabited

def Support.ofBits (yes no : Bool) : Support :=
  match yes, no with
  | false, false => .missing
  | true,  false => .positive
  | false, true  => .negative
  | true,  true  => .conflict

def Support.yes : Support → Bool
  | .positive | .conflict => true
  | _ => false

def Support.no : Support → Bool
  | .negative | .conflict => true
  | _ => false

theorem Support.ofBits_yes_no (s : Support) : ofBits s.yes s.no = s := by
  cases s <;> rfl

theorem Support.bits_ofBits (y n : Bool) :
    ((ofBits y n).yes, (ofBits y n).no) = (y, n) := by
  cases y <;> cases n <;> rfl

/-- 個々の条件、否定、両方必要、どちらか一方で足りる場合を組み合わせる。 -/
inductive Condition (α : Type) where
  | atom (key : α)
  | neg (child : Condition α)
  | both (left right : Condition α)
  | either (left right : Condition α)
  deriving Repr, DecidableEq, BEq

variable {α : Type}

/-- 式全体への賛否を求める。個々の条件の賛否は入力のまま残る。 -/
def Condition.eval (e : Condition α) (lookup : α → Support) : Support :=
  match e with
  | .atom k => lookup k
  | .neg c =>
    let s := c.eval lookup
    .ofBits s.no s.yes
  | .both l r =>
    let a := l.eval lookup
    let b := r.eval lookup
    .ofBits (a.yes && b.yes) (a.no || b.no)
  | .either l r =>
    let a := l.eval lookup
    let b := r.eval lookup
    .ofBits (a.yes || b.yes) (a.no && b.no)

/-- 式に現れるキーを左から順に列挙する。同じキーの再出も残す。 -/
def Condition.atoms (e : Condition α) : List α :=
  match e with
  | .atom k => [k]
  | .neg c => c.atoms
  | .both l r | .either l r => l.atoms ++ r.atoms

/-- 式に現れるキーの賛否が同じなら、ほかのキーの変更は結果に影響しない。 -/
theorem Condition.eval_congr (e : Condition α) {f g : α → Support}
    (h : ∀ k ∈ e.atoms, f k = g k) : e.eval f = e.eval g := by
  induction e with
  | atom k => exact h k (by simp [atoms])
  | neg c ih => simp only [eval, ih h]
  | both l r il ir | either l r il ir =>
    have hl := il fun k hk => h k (List.mem_append_left _ hk)
    have hr := ir fun k hk => h k (List.mem_append_right _ hk)
    simp only [eval, hl, hr]

variable (l r : Condition α) (f : α → Support)

theorem Condition.neg_neg : l.neg.neg.eval f = l.eval f := by
  simp only [eval]
  cases l.eval f <;> rfl

theorem Condition.neg_both : (l.both r).neg.eval f = (l.neg.either r.neg).eval f := by
  simp only [eval]
  cases l.eval f <;> cases r.eval f <;> rfl

theorem Condition.neg_either : (l.either r).neg.eval f = (l.neg.both r.neg).eval f := by
  simp only [eval]
  cases l.eval f <;> cases r.eval f <;> rfl

/-- 一方が否定のみなら、もう一方が欠落でも対立でも、両方必要な式は否定のみ。 -/
theorem Condition.both_negative (h : l.eval f = .negative ∨ r.eval f = .negative) :
    (l.both r).eval f = .negative := by
  simp only [eval]
  rcases h with h | h <;> simp [h, Support.yes, Support.no, Support.ofBits]

theorem Condition.either_positive (h : l.eval f = .positive ∨ r.eval f = .positive) :
    (l.either r).eval f = .positive := by
  simp only [eval]
  rcases h with h | h <;> simp [h, Support.yes, Support.no, Support.ofBits]

/-- 両方必要なとき、片方の肯定だけでは「肯定のみ」とは言えない。 -/
theorem Condition.both_positive_iff :
    (l.both r).eval f = .positive ↔ l.eval f = .positive ∧ r.eval f = .positive := by
  simp only [eval]
  cases l.eval f <;> cases r.eval f <;> decide

theorem Condition.either_negative_iff :
    (l.either r).eval f = .negative ↔ l.eval f = .negative ∧ r.eval f = .negative := by
  simp only [eval]
  cases l.eval f <;> cases r.eval f <;> decide

end WorkVocabulary
