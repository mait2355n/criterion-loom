import Chain.Statements
namespace Chain
open WorkVocabulary
set_option autoImplicit false
variable {n : Nat}

/-- 記録時点より後の行だけに結び付いた原文を、当時の目録から除く。
    行から独立に指定された資料は、そのまま目録に残す。 -/
def asKnown (f : Frame (Form n)) : Frame (Form n) :=
  let old := f.entries.filter fun c => decide (c.recordedAt ≤ f.knownBy)
  let has (xs : List (Claim (Form n))) (s : Source) :=
    xs.any fun c => decide (c.origin.passage.source = s)
  {f with entries := old, sources := f.sources.filter (fun s => has old s || !(has f.entries s))}

theorem asKnown_member (f : Frame (Form n)) (c : Claim (Form n)) :
    c ∈ (asKnown f).entries ↔ c ∈ f.entries ∧ c.recordedAt ≤ f.knownBy := by
  simp [asKnown]

/-- 同一版・異内容の原資料と、同一版・異内容の判断材料を区別する。 -/
def sourceAgreement (docs : List Source) : Bool :=
  docs.all fun a => docs.all fun b => decide (a.edition = b.edition → a = b)

def claimAgreement (claims : List (Claim (Form n))) : Bool :=
  claims.all fun a => claims.all fun b => decide (a.edition = b.edition → a = b)

theorem source_unique (docs : List Source) (ok : sourceAgreement docs = true)
    (a b : Source) (ha : a ∈ docs) (hb : b ∈ docs) (same : a.edition = b.edition) : a = b := by
  simp only [sourceAgreement,List.all_eq_true,decide_eq_true_eq] at ok
  exact ok a ha b hb same

theorem claim_unique (rows : List (Claim (Form n))) (ok : claimAgreement rows = true)
    (a b : Claim (Form n)) (ha : a ∈ rows) (hb : b ∈ rows) (same : a.edition = b.edition) : a = b := by
  simp only [claimAgreement,List.all_eq_true,decide_eq_true_eq] at ok
  exact ok a ha b hb same

/-- 照合に使う記録だけを保つ。関数そのものの同一性を判定せず、規則の出所とここでの適用先を残す。 -/
structure Evidence (n : Nat) where
  query : Query
  knownBy : Nat
  coverage : Coverage
  keys : List (Atom (Form n))
  gaps : List (Atom (Form n))
  claims : List (Claim (Form n))
  sources : List Source
  restrictions : List (Provenance × List (Atom (Form n)))
  findings : List Finding
  deriving DecidableEq

def evidenceFor (f : Frame (Form n)) (keys : List (Atom (Form n))) : Evidence n :=
  let view := asKnown f
  let used := fun a => keys.any fun k => view.related k a
  let rows := view.entries.filter fun c => used c.content.atom
  let relevant := (keys ++ rows.map (·.content.atom) ++ view.gaps.filter used).eraseDups
  let docs := rows.map (·.origin.passage.source)
  let rules := (keys.flatMap view.rules).map (fun r => (r.origin,relevant.filter r.includes))
  ⟨view.query,view.knownBy,view.coverage,relevant,view.gaps.filter used,rows,
   (docs ++ view.sources.filter (fun s => docs.any (·.edition == s.edition))).eraseDups,
   rules.eraseDups,keys.map view.finding⟩

def Evidence.documents (ev : Evidence n) : List Source :=
  ev.sources ++ ev.restrictions.map (fun pair => pair.1.passage.source)

/-- 本人の承認とは無関係な、実施または検査に関する直接の記録か。 -/
def directRecord (x : Provenance) : Bool :=
  decide (x.voice = .direct) && x.passage.source.speaker.confirmed.isSome &&
    x.passage.source.writer.confirmed.isSome && x.interpreter.confirmed.isSome

end Chain
