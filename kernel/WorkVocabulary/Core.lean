import Std

/-!
第一の区別は「同じ対象」「同じ版」「同じ表記」「別の対象だが派生した」。
識別子の発行や人物の認証は利用側が行う。ラベルや内容の一致から発行しない。
-/
namespace WorkVocabulary
set_option autoImplicit false

/-- 他の種類の番号を渡せないよう、識別子に用途を付ける。 -/
inductive SortKey where
  | work | entity | concept | source | claim | proposal | decision | agent
  | purpose | audience | task | check | action
  deriving Repr, DecidableEq

/-- 同一の発行範囲で安定な番号。別の制作物を併合するときは発行範囲も key に含める。 -/
structure Id (kind : SortKey) where
  key : String
  nonempty : key ≠ ""
  deriving DecidableEq, Repr

/-- 版は正の整数。番号の大小だけから内容の互換性は導かない。 -/
structure Version where
  number : Nat
  positive : 0 < number
  deriving DecidableEq, Repr

def Version.first : Version := ⟨1, by decide⟩
def Version.next (v : Version) : Version := ⟨v.number + 1, by omega⟩

theorem Version.next_ne (v : Version) : v.next ≠ v := by
  intro h
  have bad := congrArg Version.number h
  simp [Version.next] at bad

structure Edition (kind : SortKey) where
  id : Id kind
  version : Version
  deriving DecidableEq, Repr

abbrev Work := Edition .work
abbrev Entity := Edition .entity
abbrev Concept := Edition .concept

/-- 識別子の前の表示名。実体の比較には target を使う。 -/
structure Labelled (kind : SortKey) where
  label : String
  target : Edition kind
  deriving DecidableEq, Repr

/-- 確認した参照、未確認の候補、別の実体への派生関係。 -/
inductive Link where
  | ref | candidate | derivedFrom
  deriving Repr, DecidableEq

inductive Identity where
  | same | distinct | unresolved | mismatch
  deriving Repr, DecidableEq

variable {k : SortKey}

/-- 表記ではなく、申告された関係と双方の識別子を照合する。 -/
def identify (link : Link) (a b : Labelled k) : Identity :=
  match link with
  | .candidate => .unresolved
  | .ref => if a.target.id = b.target.id then .same else .mismatch
  | .derivedFrom => if a.target.id = b.target.id then .mismatch else .distinct

def sameEdition (link : Link) (a b : Labelled k) : Bool :=
  decide (identify link a b = .same ∧ a.target.version = b.target.version)

theorem identity_ignores_label (link : Link) (a b : Labelled k) (x y : String) :
    identify link {a with label := x} {b with label := y} = identify link a b := by
  cases link <;> rfl

theorem same_only_by_ref (link : Link) (a b : Labelled k) :
    identify link a b = .same ↔ link = .ref ∧ a.target.id = b.target.id := by
  cases link <;> simp [identify] <;> split <;> simp_all

theorem same_edition_iff (link : Link) (a b : Labelled k) :
    sameEdition link a b = true ↔ link = .ref ∧ a.target = b.target := by
  simp only [sameEdition, decide_eq_true_eq, same_only_by_ref]
  rcases a with ⟨_,⟨_,_⟩⟩
  rcases b with ⟨_,⟨_,_⟩⟩
  simp [and_assoc]

theorem candidate_insufficient (a b : Labelled k) :
    sameEdition .candidate a b = false := by simp [sameEdition, identify]

/-- ある版の構成要素。構成と派生を区別する。循環のない全階層は仮定しない。 -/
structure PartOf where
  part : Entity
  whole : Entity
  different : part.id ≠ whole.id
  deriving Repr, DecidableEq

/-- 制作物の版・用途・相手が一致する範囲。用途の包含や推定した既定値は設けない。 -/
structure Context where
  work : Work
  purpose : Id .purpose
  audience : Id .audience
  deriving Repr, DecidableEq

/-- 同じ時計の時点を用いる。始点を含み終点を含まない。none は明示された期限なし。 -/
structure Window where
  start : Nat
  stop : Option Nat
  valid : ∀ t, stop = some t → start < t
  deriving Repr, DecidableEq

def Window.since (start : Nat) : Window := ⟨start, none, by simp⟩
def Window.untilAt (start stop : Nat) (h : start < stop) : Window :=
  ⟨start, some stop, by simp [h]⟩

def Window.contains (w : Window) (time : Nat) : Bool :=
  decide (w.start ≤ time) && w.stop.all (time < ·)

theorem Window.before_start (w : Window) (t : Nat) (h : t < w.start) :
    w.contains t = false := by simp [contains, Nat.not_le.mpr h]

theorem Window.at_end (w : Window) (t : Nat) (h : w.stop = some t) :
    w.contains t = false := by simp [contains, h]

/-- 効力を調べたい時点。記録を書き込んだ時刻とは別。 -/
structure Query where
  context : Context
  time : Nat
  deriving Repr, DecidableEq

structure Scope where
  context : Context
  window : Window
  deriving Repr, DecidableEq

def Scope.applies (s : Scope) (q : Query) : Bool :=
  decide (s.context = q.context) && s.window.contains q.time

theorem Scope.only_here (s : Scope) (q : Query) (ok : s.applies q = true) :
    s.context = q.context ∧ s.window.contains q.time = true := by
  simpa [applies] using ok

theorem Scope.other_edition (s : Scope) (q : Query)
    (h : s.context.work.version ≠ q.context.work.version) : s.applies q = false := by
  have ne : s.context ≠ q.context := fun eq => h (congrArg (fun c => c.work.version) eq)
  simp [applies,ne]

/-- 欠けている情報を、明示された値や候補と分ける。 -/
inductive Known (α : Type) where
  | missing
  | candidate (value : α)
  | identified (value : α)
  deriving Repr, DecidableEq

def Known.confirmed {α : Type} : Known α → Option α
  | .identified x => some x
  | _ => none

theorem Known.confirmed_iff {α : Type} (k : Known α) (x : α) :
    k.confirmed = some x ↔ k = .identified x := by cases k <;> simp [confirmed]

/-- 原文の終端を確認できない時、古い判断は履歴としてだけ読める。 -/
inductive Coverage where
  | throughEnd | partialHistory
  deriving Repr, DecidableEq


/-- 数値の番号を種類ごとの識別子にする。発行範囲の分離は利用側で行う。 -/
def Id.ofNat {kind : SortKey} (n : Nat) : Id kind :=
  ⟨"#" ++ toString n, by simp⟩

def Version.ofNat? (n : Nat) : Option Version :=
  if h : 0 < n then some ⟨n,h⟩ else none

theorem Version.ofNat?_none (n : Nat) : ofNat? n = none ↔ n = 0 := by
  simp [ofNat?]

end WorkVocabulary
