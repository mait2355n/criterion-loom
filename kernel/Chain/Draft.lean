import Chain.Contract
/-!
制作途中の観測。記録がない場合と、記録があって一部の欄をまだ調べていない場合を区別する。
仮に埋めた値を観測の記録に戻さない。
-/
namespace Chain.Draft
set_option autoImplicit false
variable {n : Nat}
abbrev Reading (n : Nat) := Fin n → Option Bool
abbrev Rule (n : Nat) := Output n → Bool

/-- 確認できた欄は全て固定する。 -/
def fits (r : Reading n) (o : Output n) : Bool :=
  (List.finRange n).all fun k => r k == none || r k == some (o k)

theorem fits_iff (r : Reading n) (o : Output n) :
    fits r o = true ↔ ∀ i, r i = none ∨ r i = some (o i) := by
  simp [fits,List.all_eq_true]

theorem possible (r : Reading n) : ∃ o, fits r o = true := by
  refine ⟨fun i => (r i).getD false,(fits_iff _ _).mpr ?_⟩
  intro i
  cases r i <;> simp

def model (r : Reading n) (p : Rule n) (b : Bool) : Option (Output n) :=
  witness fun o => fits r o && p o == b

theorem model_of (r : Reading n) (p : Rule n) (b : Bool) {o : Output n}
    (h : model r p b = some o) : fits r o = true ∧ p o = b := by
  simpa using (witness_some (fun x => fits r x && p x == b) h)

theorem model_none (r : Reading n) (p : Rule n) (b : Bool) :
    model r p b = none ↔ ∀ o, fits r o = true → p o ≠ b := by
  simp [model,witness_none_iff,Bool.and_eq_false_imp]

inductive Result where
  | met | unmet | unconfirmed
  deriving DecidableEq, Repr

def result (r : Reading n) (p : Rule n) : Result :=
  if (model r p false).isNone then .met
  else if (model r p true).isNone then .unmet
  else .unconfirmed

theorem met_iff (r : Reading n) (p : Rule n) :
    result r p = .met ↔ ∀ o, fits r o = true → p o = true := by
  have e : result r p = .met ↔ model r p false = none := by
    unfold result
    cases model r p false <;> cases model r p true <;> simp
  rw [e,model_none]
  simp

theorem unmet_iff (r : Reading n) (p : Rule n) :
    result r p = .unmet ↔ ∀ o, fits r o = true → p o = false := by
  have e : result r p = .unmet ↔ model r p false ≠ none ∧ model r p true = none := by
    unfold result
    cases model r p false <;> cases model r p true <;> simp
  rw [e,ne_eq,model_none,model_none]
  constructor
  · rintro ⟨_,h⟩
    simpa using h
  · intro h
    obtain ⟨o,ok⟩ := possible r
    exact ⟨fun m => (m o ok) (h o ok),fun a ha => by simp [h a ha]⟩

theorem undecided_iff (r : Reading n) (p : Rule n) :
    result r p = .unconfirmed ↔
    (∃ o, fits r o = true ∧ p o = true) ∧ (∃ o, fits r o = true ∧ p o = false) := by
  have e : result r p = .unconfirmed ↔ model r p true ≠ none ∧ model r p false ≠ none := by
    unfold result
    cases model r p true <;> cases model r p false <;> simp
  rw [e]
  simp [model,witness_exists]

/-- 一欄だけを変え、どちらも既知の情報を保つ場合の対照。 -/
def flip (o : Output n) (k : Fin n) : Output n :=
  fun i => if i = k then !(o i) else o i

theorem flip_twice (o : Output n) (k : Fin n) : flip (flip o k) k = o := by
  funext i
  by_cases h : i = k <;> simp [flip,h]

def pivot (r : Reading n) (p : Rule n) (k : Fin n) : Option (Output n) :=
  witness fun o => fits r o && p o && fits r (flip o k) && !(p (flip o k))

theorem pivot_iff (r : Reading n) (p : Rule n) (k : Fin n) :
    pivot r p k ≠ none ↔ ∃ o, fits r o = true ∧ p o = true ∧
       fits r (flip o k) = true ∧ p (flip o k) = false := by
  simp [pivot,witness_exists,and_assoc]

theorem pivot_evidence (r : Reading n) (p : Rule n) (k : Fin n) {o : Output n}
    (h : pivot r p k = some o) :
    r k = none ∧ fits r o = true ∧ p o = true ∧ fits r (flip o k) = true ∧ p (flip o k) = false := by
  have m : fits r o = true ∧ p o = true ∧ fits r (flip o k) = true ∧ p (flip o k) = false := by
    simpa [and_assoc] using witness_some
      (fun x => fits r x && p x && fits r (flip x k) && !(p (flip x k))) h
  refine ⟨?_,m⟩
  rcases (fits_iff _ _).mp m.1 k with absent | left
  · exact absent
  rcases (fits_iff _ _).mp m.2.2.1 k with absent | right
  · exact absent
  have both := left.symm.trans right
  cases e : o k <;> simp [flip,e] at both

/-- 結論が分かれる時は、未確認の一欄だけが異なる二例を必ず示せる。 -/
theorem pivot_exists_iff (r : Reading n) (p : Rule n) :
    (∃ k, pivot r p k ≠ none) ↔ result r p = .unconfirmed := by
  rw [undecided_iff]
  constructor
  · rintro ⟨k,h⟩
    obtain ⟨o,a,b,c,d⟩ := (pivot_iff _ _ _).mp h
    exact ⟨⟨o,a,b⟩,⟨flip o k,c,d⟩⟩
  · rintro ⟨⟨x,hx,px⟩,⟨y,hy,py⟩⟩
    -- 先頭から一欄ずつ x を y へ替え、最初に結論の変わる境を探す。
    let m (l : Nat) : Output n := fun j => if j.val < l then y j else x j
    have valid (l : Nat) : fits r (m l) = true := by
      apply (fits_iff _ _).mpr
      intro j
      by_cases lt : j.val < l
      · simpa [m,lt] using (fits_iff _ _).mp hy j
      · simpa [m,lt] using (fits_iff _ _).mp hx j
    have left : m 0 = x := by funext j; simp [m]
    have right : m n = y := by funext j; simp [m,j.isLt]
    have boundary (l : Nat) (bound : l ≤ n) (endFalse : p (m l) = false) :
        ∃ k, pivot r p k ≠ none := by
      induction l with
      | zero => simp [left,px] at endFalse
      | succ l ih =>
        cases prior : p (m l) with
        | false => exact ih (by omega) prior
        | true =>
          let k : Fin n := ⟨l,bound⟩
          have others (j : Fin n) (diff : j ≠ k) : m (l+1) j = m l j := by
            have ne : j.val ≠ l := fun h => diff (Fin.ext h)
            have step : j.val < l+1 ↔ j.val < l := by omega
            simp only [m,step]
          have changes : m (l+1) k ≠ m l k := by
            intro same
            have eq : m (l+1) = m l := by
              funext j
              by_cases e : j = k
              · exact e ▸ same
              · exact others j e
            simp [eq,prior] at endFalse
          have move : flip (m l) k = m (l+1) := by
            funext j
            by_cases e : j = k
            · subst j
              simp [flip]
              cases a : m (l+1) k <;> cases b : m l k <;> simp [a,b] at changes ⊢
            · simpa [flip,e] using (others j e).symm
          exact ⟨k,(pivot_iff _ _ _).mpr ⟨m l,valid l,prior,move.symm ▸ valid (l+1),
            by rwa [move]⟩⟩
    exact boundary n (Nat.le_refl n) (right.symm ▸ py)

theorem complete (o : Output n) (p : Rule n) :
    result (fun i => some (o i)) p = if p o then .met else .unmet := by
  have only : ∀ x, fits (fun i => some (o i)) x = true → x = o := by
    intro x h
    funext i
    simpa [eq_comm] using (fits_iff _ _).mp h i
  cases decision : p o
  · exact (unmet_iff _ _).mpr fun x h => (only x h).symm ▸ decision
  · exact (met_iff _ _).mpr fun x h => (only x h).symm ▸ decision

end Chain.Draft
