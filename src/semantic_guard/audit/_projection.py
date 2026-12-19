"""Lossless projection helpers from workflow rule dictionaries into v2 envelopes."""

from __future__ import annotations

import hashlib
import re
from collections.abc import Mapping, Sequence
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
)

_ID_SANITIZE = re.compile(r"[^A-Za-z0-9._:/-]+")


def safe_stable_id(raw: str, prefix: str = "id") -> str:
    """Sanitize any arbitrary string into a valid v2 ``stableId``."""
    cleaned = _ID_SANITIZE.sub("-", str(raw).strip()).strip("-")
    if not cleaned or not cleaned[0].isalnum():
        digest = hashlib.sha256(str(raw).encode("utf-8")).hexdigest()[:12]
        return f"{prefix}.{digest}"
    return cleaned[:200]


def map_workflow_severity(value: str) -> Severity:
    lowered = str(value).lower()
    if lowered == "blocker":
        return Severity.BLOCKER
    if lowered == "major":
        return Severity.MAJOR
    if lowered == "minor":
        return Severity.MINOR
    return Severity.INFO


def extract_workflow_items(
    raw_result: Mapping[str, Any],
    *,
    source_text: str,
    evidence_id: str,
    id_prefix: str,
) -> tuple[list[AuditFinding], list[UnknownItem], list[HumanDecisionItem]]:
    """Convert workflow ``findings`` and ``missing`` into typed v2 objects."""
    findings: list[AuditFinding] = []
    unknowns: list[UnknownItem] = []
    human_decisions: list[HumanDecisionItem] = []

    raw_findings = raw_result.get("findings") or ()
    for idx, entry in enumerate(raw_findings):
        if not isinstance(entry, Mapping):
            continue
        severity = map_workflow_severity(str(entry.get("severity", "info")))
        rule_id = safe_stable_id(
            str(entry.get("rule_id") or f"{id_prefix}.rule.{idx}"),
            prefix="rule",
        )
        finding_id = safe_stable_id(f"finding.{id_prefix}.{idx}.{rule_id}", prefix="finding")
        category = str(entry.get("category") or "general").strip()[:120] or "general"
        message = str(entry.get("finding") or entry.get("message") or rule_id).strip() or rule_id
        suggested_fix = str(entry.get("suggested_fix") or "")
        evidence_excerpt = str(entry.get("evidence") or "")
        needs_human = bool(entry.get("needs_human_decision", False))

        spans: list[SourceSpan] = []
        if evidence_excerpt and source_text:
            pos = source_text.find(evidence_excerpt)
            if pos >= 0:
                spans.append(
                    SourceSpan(
                        start=pos,
                        end=pos + len(evidence_excerpt),
                        excerpt=evidence_excerpt,
                    )
                )

        findings.append(
            AuditFinding(
                finding_id=finding_id,
                rule_id=rule_id,
                severity=severity,
                category=category,
                message=message,
                suggested_fix=suggested_fix,
                spans=tuple(spans),
                evidence_ids=(evidence_id,),
                needs_human_decision=needs_human,
            )
        )
        if needs_human:
            human_decisions.append(
                HumanDecisionItem(
                    decision_id=safe_stable_id(f"decision.{id_prefix}.{idx}", prefix="decision"),
                    prompt=message,
                    options=("accept", "request_revision", "defer"),
                    reason=f"Flagged by rule {rule_id}",
                    blocking=severity in {Severity.BLOCKER, Severity.MAJOR},
                )
            )

    for idx, item in enumerate(raw_result.get("missing") or ()):
        label = str(item).strip()
        if not label:
            continue
        unknowns.append(
            UnknownItem(
                unknown_id=safe_stable_id(f"unknown.{id_prefix}.missing.{idx}.{label}", prefix="unknown"),
                question=f"Missing required element or evidence: {label}",
                reason=f"Reported missing by {id_prefix} audit",
                blocking=True,
                owner="human",
                related_obligation_ids=(safe_stable_id(f"ob.{id_prefix}.rules", prefix="ob"),),
            )
        )

    return findings, unknowns, human_decisions


def derive_workflow_obligation(
    raw_result: Mapping[str, Any],
    *,
    obligation_id: str,
    description: str,
    evidence_id: str,
    required_min_tier: EvidenceTier = EvidenceTier.STRUCTURED_DOC,
) -> tuple[ObligationVerdict, Disposition]:
    """Map workflow ``status`` and findings to an obligation verdict and disposition."""
    status = str(raw_result.get("status", "warn")).lower()
    raw_findings = [item for item in (raw_result.get("findings") or ()) if isinstance(item, Mapping)]
    has_blocker = any(str(item.get("severity", "")).lower() == "blocker" for item in raw_findings)
    has_major = any(str(item.get("severity", "")).lower() == "major" for item in raw_findings)
    has_missing = bool(raw_result.get("missing"))

    if status == "block" or has_blocker:
        ob_state = ObligationState.REFUTED
        finality = Finality.TERMINAL
        disposition = Disposition.BLOCK
        reason = f"workflow status={status} (blocker finding present)"
    elif status == "warn" or has_major or has_missing:
        ob_state = ObligationState.UNPROVED
        finality = Finality.PROVISIONAL
        disposition = Disposition.WARN
        reason = f"workflow status={status} (warnings or missing items present)"
    else:
        ob_state = ObligationState.SATISFIED
        finality = Finality.TERMINAL
        disposition = Disposition.PASS
        reason = "All selected workflow rules passed."

    verdict = ObligationVerdict(
        obligation_id=obligation_id,
        description=description,
        state=ob_state,
        finality=finality,
        required_min_tier=required_min_tier,
        blocking=True,
        supporting_evidence_ids=(evidence_id,) if ob_state == ObligationState.SATISFIED else (),
        contradicting_evidence_ids=(evidence_id,) if ob_state == ObligationState.REFUTED else (),
        reason=reason,
    )
    return verdict, disposition


def project_workflow_result_to_v2(
    raw_result: Mapping[str, Any],
    *,
    audit_kind: str,
    subject_kind: str,
    source_text: str,
    id_prefix: str,
    description: str,
    limitations: Sequence[str] = (),
    input_tier: EvidenceTier = EvidenceTier.STRUCTURED_DOC,
    recorded_at: str | None = None,
) -> dict[str, Any]:
    """Wrap a workflow rule audit result into a sealed ``semantic-guard-audit/v2`` envelope."""
    digest = hashlib.sha256(source_text.encode("utf-8")).hexdigest()
    subject = SubjectRef(
        subject_id=safe_stable_id(f"{subject_kind}.{digest[:24]}", prefix=subject_kind),
        subject_kind=subject_kind,
        digest=ContentDigest(value=digest),
        label=f"{audit_kind} input",
    )
    ev_id = "ev.input.document"
    evidence = (
        EvidenceItem(
            evidence_id=ev_id,
            tier=input_tier,
            summary=f"Input text evaluated by {audit_kind} rules",
            source_ref=f"input:{subject.subject_id}",
            digest=ContentDigest(value=digest),
            metadata={
                "workflow_phase": raw_result.get("phase"),
                "workflow_status": raw_result.get("status"),
                "workflow_score": raw_result.get("score"),
            },
        ),
    )
    findings, unknowns, human_decisions = extract_workflow_items(
        raw_result,
        source_text=source_text,
        evidence_id=ev_id,
        id_prefix=id_prefix,
    )
    ob_verdict, disposition = derive_workflow_obligation(
        raw_result,
        obligation_id=safe_stable_id(f"ob.{id_prefix}.rules", prefix="ob"),
        description=description,
        evidence_id=ev_id,
        required_min_tier=input_tier,
    )
    default_limitations = (
        "Deterministic lexical/structural rules do not prove factual truth or human acceptance.",
        "Workflow disposition 'pass' means only that selected rules did not flag a stop condition.",
    )
    return build_audit_envelope(
        audit_kind=audit_kind,
        subject=subject,
        obligations=(ob_verdict,),
        evidence=evidence,
        findings=findings,
        unknowns=unknowns,
        human_decisions_required=human_decisions,
        disposition=disposition,
        limitations=tuple(limitations) if limitations else default_limitations,
        recorded_at=recorded_at,
    )


__all__ = [
    "derive_workflow_obligation",
    "extract_workflow_items",
    "map_workflow_severity",
    "project_workflow_result_to_v2",
    "safe_stable_id",
]
