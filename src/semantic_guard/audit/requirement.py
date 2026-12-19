"""Unified v2 audit wrapper for structured functional requirement relation checks."""

from __future__ import annotations

import hashlib
import re
from collections.abc import Mapping
from typing import Any

from semantic_guard.core.envelope import build_audit_envelope
from semantic_guard.core.models import (
    AuditFinding,
    ContentDigest,
    Disposition,
    EvidenceItem,
    EvidenceTier,
    Finality,
    HumanDecisionItem,
    ObligationState,
    ObligationVerdict,
    Severity,
    SourceSpan,
    SubjectRef,
    UnknownItem,
    tier_satisfies,
)
from semantic_guard.engine import audit_requirement_relations
from semantic_guard.llm_candidates import SubmittedLLMCandidateProvider
from semantic_guard.models import Challenge, Outcome, Workflow
from semantic_guard.providers import AnalysisProvider

_ID_SANITIZE = re.compile(r"[^A-Za-z0-9._:/-]+")
_REQUIREMENT_LIMITATIONS = (
    "Evaluates one bounded structured functional requirement record at a time.",
    "Morphology is nlp_signal (signal_only); dependency and LLM submissions are llm_candidate (candidate_only).",
    "Candidate-only or signal-only evidence can never satisfy a structured_doc requirement obligation.",
    "Workflow disposition 'pass' is not correctness proof or human acceptance.",
)


def _safe_id(raw: str, prefix: str) -> str:
    cleaned = _ID_SANITIZE.sub("-", raw.strip()).strip("-")
    if not cleaned or not cleaned[0].isalnum():
        return f"{prefix}.{cleaned or 'unknown'}"
    return cleaned[:200]


def _stage_to_tier(stage: str) -> EvidenceTier:
    if stage == "morphology":
        return EvidenceTier.NLP_SIGNAL
    if stage in {"dependency_parse", "llm_candidate"}:
        return EvidenceTier.LLM_CANDIDATE
    return EvidenceTier.STRUCTURED_DOC


def _map_outcome(outcome: Outcome, challenge: Challenge) -> ObligationState:
    if outcome == Outcome.INVALID:
        return ObligationState.INVALID
    if challenge == Challenge.CONFLICT:
        return ObligationState.CONFLICT
    if outcome == Outcome.SATISFIED:
        return ObligationState.SATISFIED
    if outcome == Outcome.REFUTED:
        return ObligationState.REFUTED
    if outcome == Outcome.NOT_APPLICABLE:
        return ObligationState.NOT_APPLICABLE
    return ObligationState.UNPROVED


def audit_requirement_v2(
    text: str,
    *,
    analysis_mode: str = "assurance",
    morphology_provider: AnalysisProvider | None = None,
    dependency_provider: AnalysisProvider | None = None,
    llm_candidate_bundle: Mapping[str, Any] | None = None,
    recorded_at: str | None = None,
) -> dict[str, Any]:
    """Audit one structured functional requirement into ``semantic-guard-audit/v2``."""
    llm_provider = (
        SubmittedLLMCandidateProvider(llm_candidate_bundle)
        if llm_candidate_bundle is not None
        else None
    )
    report = audit_requirement_relations(
        text,
        analysis_mode=analysis_mode,  # type: ignore[arg-type]
        morphology_provider=morphology_provider,
        dependency_provider=dependency_provider,
        llm_provider=llm_provider,
    )
    source_digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
    subject = SubjectRef(
        subject_id=_safe_id(report.source_id, "requirement"),
        subject_kind="requirement",
        digest=ContentDigest(value=source_digest),
        label=f"{report.profile_id}@{report.profile_version}",
    )

    evidence: list[EvidenceItem] = [
        EvidenceItem(
            evidence_id="ev.requirement.source",
            tier=EvidenceTier.STRUCTURED_DOC,
            summary="Structured functional requirement input record",
            source_ref=report.source_id,
            digest=ContentDigest(value=source_digest),
            metadata={"record_mode": report.record.record_mode},
        )
    ]
    seen_evidence: set[str] = {"ev.requirement.source"}

    def add_evidence(item: EvidenceItem) -> str:
        if item.evidence_id in seen_evidence:
            return item.evidence_id
        seen_evidence.add(item.evidence_id)
        evidence.append(item)
        return item.evidence_id

    for attempt in report.analysis_attempts:
        tier = _stage_to_tier(attempt.stage)
        eid = _safe_id(f"ev.provider.{attempt.stage}.{attempt.provider_id}", "ev.provider")
        add_evidence(
            EvidenceItem(
                evidence_id=eid,
                tier=tier,
                summary=f"{attempt.stage} provider {attempt.provider_id} ({attempt.status})",
                source_ref=f"provider:{attempt.provider_id}",
                metadata={
                    "stage": attempt.stage,
                    "provider_version": attempt.provider_version,
                    "resource_version": attempt.resource_version,
                    "status": attempt.status,
                    "fulfilled_capabilities": list(attempt.fulfilled_capabilities),
                    "missing_capabilities": list(attempt.missing_capabilities),
                    "authority": "signal_only" if tier == EvidenceTier.NLP_SIGNAL else "candidate_only",
                },
            )
        )

    obligations: list[ObligationVerdict] = []
    findings: list[AuditFinding] = []
    unknowns: list[UnknownItem] = []
    human_decisions: list[HumanDecisionItem] = []

    for ob in report.result.obligations:
        ob_id = _safe_id(ob.obligation_id, "ob")
        state = _map_outcome(ob.outcome, ob.challenge)
        supporting: list[str] = []
        contradicting: list[str] = []
        spans: list[SourceSpan] = []

        for sp in ob.source_spans:
            if 0 <= sp.start <= sp.end <= len(text):
                spans.append(SourceSpan(start=sp.start, end=sp.end, excerpt=text[sp.start : sp.end]))

        for ref in ob.provenance:
            stage_id = ref.authority.stage_id
            tier = (
                EvidenceTier.NLP_SIGNAL
                if "morph" in stage_id
                else EvidenceTier.LLM_CANDIDATE
                if ("dep" in stage_id or "llm" in stage_id)
                else EvidenceTier.STRUCTURED_DOC
            )
            eid = _safe_id(f"ev.ref.{ref.evidence_id}", "ev.ref")
            span_obj = None
            if ref.source_span and 0 <= ref.source_span.start <= ref.source_span.end <= len(text):
                span_obj = SourceSpan(
                    start=ref.source_span.start,
                    end=ref.source_span.end,
                    excerpt=text[ref.source_span.start : ref.source_span.end],
                )
            add_evidence(
                EvidenceItem(
                    evidence_id=eid,
                    tier=tier,
                    summary=ref.summary or f"Provenance from {stage_id}",
                    source_ref=ref.source_ref,
                    span=span_obj,
                    metadata={"role": ref.role.value, "stage_id": stage_id},
                )
            )
            if ref.role.value == "challenge":
                contradicting.append(eid)
            else:
                supporting.append(eid)

        # Ensure satisfied obligations always preserve a sufficient structured_doc proof if engine satisfied them.
        if state == ObligationState.SATISFIED:
            has_sufficient = any(
                tier_satisfies(
                    next(item.tier for item in evidence if item.evidence_id == eid),
                    EvidenceTier.STRUCTURED_DOC,
                )
                for eid in supporting
            )
            if not has_sufficient:
                # Downgrade rather than violating epistemic invariants with weak-only evidence.
                state = ObligationState.UNPROVED

        finality = (
            Finality.INVALID
            if state == ObligationState.INVALID
            else Finality.PROVISIONAL
            if state == ObligationState.UNPROVED
            else Finality(ob.finality.value)
        )
        reason = "; ".join(ob.unknown_reasons or ob.residual_risks) or ob.outcome.value

        obligations.append(
            ObligationVerdict(
                obligation_id=ob_id,
                description=f"Requirement relation obligation: {ob.obligation_id}",
                state=state,
                finality=finality,
                required_min_tier=EvidenceTier.STRUCTURED_DOC,
                blocking=bool(ob.required),
                supporting_evidence_ids=tuple(supporting),
                contradicting_evidence_ids=tuple(contradicting),
                reason=reason,
                rule_id=_safe_id(ob.obligation_id, "rule"),
            )
        )

        if state in {ObligationState.REFUTED, ObligationState.CONFLICT, ObligationState.INVALID}:
            findings.append(
                AuditFinding(
                    finding_id=_safe_id(f"finding.{ob_id}", "finding"),
                    rule_id=_safe_id(ob.obligation_id, "rule"),
                    severity=Severity.BLOCKER if ob.required else Severity.MAJOR,
                    category="requirement-relation",
                    message=f"Obligation {ob.obligation_id} evaluated as {state.value}: {reason}",
                    suggested_fix="Clarify the structured requirement fields or resolve the conflicting spans.",
                    spans=tuple(spans),
                    evidence_ids=tuple(contradicting or supporting),
                    needs_human_decision=state in {ObligationState.CONFLICT, ObligationState.REFUTED},
                )
            )
        elif state == ObligationState.UNPROVED and ob.required:
            unknowns.append(
                UnknownItem(
                    unknown_id=_safe_id(f"unknown.{ob_id}", "unknown"),
                    question=f"How should unresolved obligation {ob.obligation_id} be established?",
                    reason=reason,
                    blocking=True,
                    owner="human",
                    related_obligation_ids=(ob_id,),
                )
            )

    for idx, unresolved in enumerate(report.remaining_unresolved_obligations):
        uid = _safe_id(f"unknown.unresolved.{idx}.{unresolved.obligation_id}", "unknown")
        unknowns.append(
            UnknownItem(
                unknown_id=uid,
                question=f"Unresolved obligation {unresolved.obligation_id} requires further inspection.",
                reason=", ".join(unresolved.reason_codes) or "unresolved",
                blocking=True,
                owner="human",
                related_obligation_ids=(_safe_id(unresolved.obligation_id, "ob"),),
            )
        )

    for req in report.result.decision_requests:
        human_decisions.append(
            HumanDecisionItem(
                decision_id=_safe_id(req.request_id, "decision"),
                prompt=f"{req.issue_class} ({req.epistemic_state})",
                options=("accept", "request_revision", "defer"),
                reason="; ".join(req.resolution_conditions),
                blocking=True,
            )
        )

    workflow_map = {
        Workflow.PASS: Disposition.PASS,
        Workflow.WARN: Disposition.WARN,
        Workflow.BLOCK: Disposition.BLOCK,
    }
    disposition = workflow_map[report.result.workflow]
    if disposition == Disposition.PASS and any(
        ob.blocking
        and ob.state
        in {
            ObligationState.REFUTED,
            ObligationState.CONFLICT,
            ObligationState.INVALID,
            ObligationState.UNPROVED,
        }
        for ob in obligations
    ):
        disposition = (
            Disposition.BLOCK
            if any(
                ob.blocking
                and ob.state
                in {ObligationState.REFUTED, ObligationState.CONFLICT, ObligationState.INVALID}
                for ob in obligations
            )
            else Disposition.WARN
        )

    return build_audit_envelope(
        audit_kind="requirement-relation",
        subject=subject,
        obligations=obligations,
        evidence=evidence,
        findings=findings,
        unknowns=unknowns,
        human_decisions_required=human_decisions,
        disposition=disposition,
        limitations=_REQUIREMENT_LIMITATIONS,
        recorded_at=recorded_at,
    )


__all__ = ["audit_requirement_v2"]
