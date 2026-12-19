import Std
import Lean.Data.Json

/-! Formal epistemic evidence-tier ceiling rules for Criterion Loom v2.
    Mirrors `semantic_guard.core.models.tier_satisfies`. -/

namespace Epistemic.Evidence
open Lean
set_option autoImplicit false

inductive EvidenceTier where
  | observedTool
  | observedGit
  | formalLean
  | structuredDoc
  | nlpSignal
  | llmCandidate
  | selfReport
  deriving DecidableEq, Repr

def EvidenceTier.ofString? : String → Option EvidenceTier
  | "observed_tool" => some .observedTool
  | "observed_git" => some .observedGit
  | "formal_lean" => some .formalLean
  | "structured_doc" => some .structuredDoc
  | "nlp_signal" => some .nlpSignal
  | "llm_candidate" => some .llmCandidate
  | "self_report" => some .selfReport
  | _ => none

def isStrong : EvidenceTier → Bool
  | .observedTool | .observedGit | .formalLean => true
  | _ => false

/-- Return `true` only when `actual` is epistemically sufficient for `required`. -/
def satisfiesRequirement (required actual : EvidenceTier) : Bool :=
  if actual == required then true
  else match required with
  | .observedTool | .observedGit | .formalLean => false
  | .structuredDoc => isStrong actual
  | .nlpSignal => isStrong actual || actual == .structuredDoc
  | .llmCandidate => actual != .selfReport
  | .selfReport => true

theorem self_report_never_satisfies_observed_tool :
    satisfiesRequirement .observedTool .selfReport = false := by
  rfl

theorem self_report_never_satisfies_observed_git :
    satisfiesRequirement .observedGit .selfReport = false := by
  rfl

theorem self_report_never_satisfies_formal_lean :
    satisfiesRequirement .formalLean .selfReport = false := by
  rfl

theorem llm_candidate_never_satisfies_observed_tool :
    satisfiesRequirement .observedTool .llmCandidate = false := by
  rfl

theorem llm_candidate_never_satisfies_observed_git :
    satisfiesRequirement .observedGit .llmCandidate = false := by
  rfl

theorem llm_candidate_never_satisfies_formal_lean :
    satisfiesRequirement .formalLean .llmCandidate = false := by
  rfl

theorem nlp_signal_never_satisfies_observed_tool :
    satisfiesRequirement .observedTool .nlpSignal = false := by
  rfl

theorem structured_doc_never_satisfies_observed_tool :
    satisfiesRequirement .observedTool .structuredDoc = false := by
  rfl

theorem tier_satisfies_refl (t : EvidenceTier) :
    satisfiesRequirement t t = true := by
  cases t <;> rfl

theorem strong_requires_exact (r a : EvidenceTier) (hr : isStrong r = true)
    (hs : satisfiesRequirement r a = true) : a = r := by
  cases r <;> cases a <;> simp [isStrong, satisfiesRequirement] at hr hs ⊢

def checkObligationJson (q : Json) : Except String Json := do
  let reqStr ← q.getObjValAs? String "required_min_tier"
  let actualStrs ← q.getObjValAs? (List String) "evidence_tiers"
  let some req := EvidenceTier.ofString? reqStr
    | throw "unknown required_min_tier"
  let actuals ← actualStrs.mapM fun s =>
    match EvidenceTier.ofString? s with
    | some t => pure t
    | none => throw "unknown evidence tier"
  let satisfied := actuals.any (satisfiesRequirement req)
  return Json.mkObj [
    ("required_min_tier", toJson reqStr),
    ("satisfied", toJson satisfied)
  ]

end Epistemic.Evidence
