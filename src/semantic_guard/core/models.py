"""Unified v2 domain models for Criterion Loom (semantic-guard)."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class EvidenceTier(str, Enum):
    """Epistemic trust tier assigned to each evidence item."""

    OBSERVED_TOOL = "observed_tool"
    OBSERVED_GIT = "observed_git"
    FORMAL_LEAN = "formal_lean"
    STRUCTURED_DOC = "structured_doc"
    NLP_SIGNAL = "nlp_signal"
    LLM_CANDIDATE = "llm_candidate"
    SELF_REPORT = "self_report"


# Explicit hierarchy for display/reporting; satisfaction uses tier_satisfies().
EVIDENCE_TIER_RANK: dict[EvidenceTier, int] = {
    EvidenceTier.FORMAL_LEAN: 5,
    EvidenceTier.OBSERVED_TOOL: 5,
    EvidenceTier.OBSERVED_GIT: 5,
    EvidenceTier.STRUCTURED_DOC: 3,
    EvidenceTier.NLP_SIGNAL: 2,
    EvidenceTier.LLM_CANDIDATE: 1,
    EvidenceTier.SELF_REPORT: 0,
}

# Exact allow-list of which evidence tiers may satisfy each required minimum tier.
# Mirrors kernel/Epistemic/Evidence.lean satisfiesRequirement.
_STRONG_TIERS = frozenset(
    {
        EvidenceTier.OBSERVED_TOOL,
        EvidenceTier.OBSERVED_GIT,
        EvidenceTier.FORMAL_LEAN,
    }
)


def tier_satisfies(actual: EvidenceTier | str, required: EvidenceTier | str) -> bool:
    """Return True only if ``actual`` is epistemically sufficient for ``required``.

    Self-reports, LLM candidates, NLP signals, and prose documents can never
    satisfy an ``observed_tool``, ``observed_git``, or ``formal_lean`` requirement.
    """
    actual_tier = actual if isinstance(actual, EvidenceTier) else EvidenceTier(actual)
    required_tier = required if isinstance(required, EvidenceTier) else EvidenceTier(required)

    if actual_tier == required_tier:
        return True
    if required_tier in _STRONG_TIERS:
        return False
    if required_tier == EvidenceTier.STRUCTURED_DOC:
        return actual_tier in _STRONG_TIERS
    if required_tier == EvidenceTier.NLP_SIGNAL:
        return actual_tier in _STRONG_TIERS or actual_tier == EvidenceTier.STRUCTURED_DOC
    if required_tier == EvidenceTier.LLM_CANDIDATE:
        return actual_tier != EvidenceTier.SELF_REPORT
    # required_tier == SELF_REPORT
    return True


class ObligationState(str, Enum):
    """Per-obligation audit outcome."""

    SATISFIED = "satisfied"
    REFUTED = "refuted"
    UNPROVED = "unproved"
    CONFLICT = "conflict"
    NOT_APPLICABLE = "not_applicable"
    INVALID = "invalid"


class Finality(str, Enum):
    """Whether an obligation verdict is provisional, terminal, or invalid."""

    PROVISIONAL = "provisional"
    TERMINAL = "terminal"
    INVALID = "invalid"


class Disposition(str, Enum):
    """Workflow routing disposition (never acceptance or approval)."""

    PASS = "pass"
    WARN = "warn"
    BLOCK = "block"


class AcceptanceStatus(str, Enum):
    """Independent human acceptance state."""

    PENDING = "pending"
    ACCEPTED = "accepted"
    REVISION_REQUESTED = "revision_requested"
    DEFERRED = "deferred"
    REJECTED = "rejected"


class Severity(str, Enum):
    """Finding severity level."""

    INFO = "info"
    MINOR = "minor"
    MAJOR = "major"
    BLOCKER = "blocker"


@dataclass(frozen=True)
class ContentDigest:
    """Typed SHA-256 content digest."""

    value: str
    algorithm: str = "sha256"

    def to_dict(self) -> dict[str, str]:
        return {"algorithm": self.algorithm, "value": self.value}


@dataclass(frozen=True)
class SourceSpan:
    """Character range in the original (unnormalized) input text."""

    start: int
    end: int
    excerpt: str
    source_id: str | None = None

    def to_dict(self) -> dict[str, Any]:
        data: dict[str, Any] = {
            "start": self.start,
            "end": self.end,
            "excerpt": self.excerpt,
        }
        if self.source_id is not None:
            data["source_id"] = self.source_id
        return data


@dataclass(frozen=True)
class SubjectRef:
    """Identity and digest binding for the audited artifact or target."""

    subject_id: str
    subject_kind: str
    digest: ContentDigest
    label: str = ""
    git_commit_sha: str | None = None

    def to_dict(self) -> dict[str, Any]:
        data: dict[str, Any] = {
            "subject_id": self.subject_id,
            "subject_kind": self.subject_kind,
            "digest": self.digest.to_dict(),
        }
        if self.label:
            data["label"] = self.label
        if self.git_commit_sha is not None:
            data["git_commit_sha"] = self.git_commit_sha
        return data


@dataclass(frozen=True)
class EvidenceItem:
    """One piece of evidence tagged with its epistemic trust tier."""

    evidence_id: str
    tier: EvidenceTier
    summary: str
    source_ref: str
    digest: ContentDigest | None = None
    span: SourceSpan | None = None
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        data: dict[str, Any] = {
            "evidence_id": self.evidence_id,
            "tier": self.tier.value,
            "summary": self.summary,
            "source_ref": self.source_ref,
        }
        if self.digest is not None:
            data["digest"] = self.digest.to_dict()
        if self.span is not None:
            data["span"] = self.span.to_dict()
        if self.metadata:
            data["metadata"] = dict(self.metadata)
        return data


@dataclass(frozen=True)
class ObligationVerdict:
    """Evaluation outcome for a single audit obligation."""

    obligation_id: str
    description: str
    state: ObligationState
    finality: Finality
    required_min_tier: EvidenceTier
    blocking: bool = True
    supporting_evidence_ids: tuple[str, ...] = ()
    contradicting_evidence_ids: tuple[str, ...] = ()
    reason: str = ""
    rule_id: str | None = None

    def to_dict(self) -> dict[str, Any]:
        data: dict[str, Any] = {
            "obligation_id": self.obligation_id,
            "description": self.description,
            "state": self.state.value,
            "finality": self.finality.value,
            "required_min_tier": self.required_min_tier.value,
            "blocking": self.blocking,
            "supporting_evidence_ids": list(self.supporting_evidence_ids),
            "contradicting_evidence_ids": list(self.contradicting_evidence_ids),
            "reason": self.reason,
        }
        if self.rule_id is not None:
            data["rule_id"] = self.rule_id
        return data


@dataclass(frozen=True)
class AuditFinding:
    """Actionable finding tied back to a rule, spans, and non-application conditions."""

    finding_id: str
    rule_id: str
    severity: Severity
    category: str
    message: str
    suggested_fix: str = ""
    spans: tuple[SourceSpan, ...] = ()
    evidence_ids: tuple[str, ...] = ()
    non_application_conditions: tuple[str, ...] = ()
    needs_human_decision: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "finding_id": self.finding_id,
            "rule_id": self.rule_id,
            "severity": self.severity.value,
            "category": self.category,
            "message": self.message,
            "suggested_fix": self.suggested_fix,
            "spans": [span.to_dict() for span in self.spans],
            "evidence_ids": list(self.evidence_ids),
            "non_application_conditions": list(self.non_application_conditions),
            "needs_human_decision": self.needs_human_decision,
        }


@dataclass(frozen=True)
class UnknownItem:
    """Explicitly unproved or ambiguous item that must not be silently resolved."""

    unknown_id: str
    question: str
    reason: str
    blocking: bool = False
    owner: str = "human"
    related_obligation_ids: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "unknown_id": self.unknown_id,
            "question": self.question,
            "reason": self.reason,
            "blocking": self.blocking,
            "owner": self.owner,
            "related_obligation_ids": list(self.related_obligation_ids),
        }


@dataclass(frozen=True)
class HumanDecisionItem:
    """Decision that stays strictly outside the audit engine."""

    decision_id: str
    prompt: str
    options: tuple[str, ...] = ("accept", "request_revision", "defer")
    reason: str = ""
    blocking: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "decision_id": self.decision_id,
            "prompt": self.prompt,
            "options": list(self.options),
            "reason": self.reason,
            "blocking": self.blocking,
        }


@dataclass(frozen=True)
class GovernanceState:
    """Governance adoption, unresolved obligations, and invalidation impact."""

    formal_authority: str = "none"
    policy_adoption_state: str = "candidate_only"
    unresolved_governance_ids: tuple[str, ...] = ()
    invalidated_targets: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "formal_authority": self.formal_authority,
            "policy_adoption_state": self.policy_adoption_state,
            "unresolved_governance_ids": list(self.unresolved_governance_ids),
            "invalidated_targets": list(self.invalidated_targets),
        }


@dataclass(frozen=True)
class AuditEnvelope:
    """Typed in-memory representation of a ``semantic-guard-audit/v2`` result."""

    audit_id: str
    audit_kind: str
    recorded_at: str
    subject: SubjectRef
    obligations: tuple[ObligationVerdict, ...]
    evidence: tuple[EvidenceItem, ...]
    findings: tuple[AuditFinding, ...]
    unknowns: tuple[UnknownItem, ...]
    human_decisions_required: tuple[HumanDecisionItem, ...]
    governance: GovernanceState
    disposition: Disposition
    limitations: tuple[str, ...]
    acceptance_status: AcceptanceStatus = AcceptanceStatus.PENDING
    acceptance_owner: str = "human"
    acceptance_note: str = ""
    schema_version: str = "semantic-guard-audit/v2"

    def material_dict(self) -> dict[str, Any]:
        """Return the canonical payload without ``envelope_digest``."""
        return {
            "schema_version": self.schema_version,
            "audit_id": self.audit_id,
            "audit_kind": self.audit_kind,
            "recorded_at": self.recorded_at,
            "subject": self.subject.to_dict(),
            "obligations": [item.to_dict() for item in self.obligations],
            "evidence": [item.to_dict() for item in self.evidence],
            "findings": [item.to_dict() for item in self.findings],
            "unknowns": [item.to_dict() for item in self.unknowns],
            "human_decisions_required": [
                item.to_dict() for item in self.human_decisions_required
            ],
            "governance": self.governance.to_dict(),
            "disposition": self.disposition.value,
            "acceptance": {
                "status": self.acceptance_status.value,
                "owner": self.acceptance_owner,
                "note": self.acceptance_note,
            },
            "limitations": list(self.limitations),
        }


__all__ = [
    "AcceptanceStatus",
    "AuditEnvelope",
    "AuditFinding",
    "ContentDigest",
    "Disposition",
    "EVIDENCE_TIER_RANK",
    "EvidenceItem",
    "EvidenceTier",
    "Finality",
    "GovernanceState",
    "HumanDecisionItem",
    "ObligationState",
    "ObligationVerdict",
    "Severity",
    "SourceSpan",
    "SubjectRef",
    "UnknownItem",
    "tier_satisfies",
]
