"""Unified v2 audit wrapper for bounded Japanese direction-binding checks."""

from __future__ import annotations

import re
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
    SubjectRef,
    UnknownItem,
)
from semantic_guard.nlp.direction import run_direction_binding_analysis
from semantic_guard.providers import AnalysisProvider

_ID_SANITIZE = re.compile(r"[^A-Za-z0-9._:/-]+")
_DIRECTION_LIMITATIONS = (
    "Only registered Japanese scalar and explicit direction-space successor forms are checked.",
    "Morphology is source-aligned nlp_signal (signal_only) material and never asserts a direction alone.",
    "Workflow disposition 'pass' does not imply unrestricted language coverage or human acceptance.",
)


def _safe_id(raw: str, prefix: str) -> str:
    cleaned = _ID_SANITIZE.sub("-", raw.strip()).strip("-")
    if not cleaned or not cleaned[0].isalnum():
        return f"{prefix}.{cleaned or 'unknown'}"
    return cleaned[:200]


def audit_direction_binding_v2(
    text: str,
    *,
    context: str = "",
    morphology_provider: AnalysisProvider | None = None,
    recorded_at: str | None = None,
) -> dict[str, Any]:
    """Audit one bounded direction-open Japanese expression into ``semantic-guard-audit/v2``."""
    analysis = run_direction_binding_analysis(
        text,
        context=context,
        morphology_provider=morphology_provider,
        recorded_at=recorded_at,
    )
    raw = analysis.raw_audit
    evaluation = raw["primary_rule_evaluation"]
    eval_state = str(evaluation["state"])
    reason_codes = tuple(str(code) for code in evaluation.get("reason_codes", ()))
    execution = raw["execution"]
    exec_status = str(execution.get("status", "not_configured"))
    rule_id = str(raw.get("rule_id", "precondition.order_direction"))

    subject = SubjectRef(
        subject_id=f"direction-input.{analysis.original_sha256[:24]}",
        subject_kind="direction-expression",
        digest=ContentDigest(value=analysis.original_sha256),
        label="direction-binding audit input",
    )

    evidence: list[EvidenceItem] = [
        EvidenceItem(
            evidence_id="ev.input.document",
            tier=EvidenceTier.STRUCTURED_DOC,
            summary="Original direction-binding text and auxiliary context",
            source_ref=f"input:{subject.subject_id}",
            digest=ContentDigest(value=analysis.original_sha256),
            metadata={"normalization_applied": analysis.normalization_applied},
        )
    ]

    supporting_ids: list[str] = ["ev.input.document"]
    if exec_status != "not_configured":
        provider_label = str(execution.get("provider_id") or "morphology")
        morph_id = _safe_id(f"ev.morphology.{provider_label}", "ev.morphology")
        evidence.append(
            EvidenceItem(
                evidence_id=morph_id,
                tier=EvidenceTier.NLP_SIGNAL,
                summary=f"Morphology provider signal ({exec_status})",
                source_ref=f"provider:{provider_label}",
                metadata={
                    "provider_id": provider_label,
                    "provider_version": execution.get("provider_version"),
                    "resource_version": execution.get("resource_version"),
                    "split_mode": execution.get("split_mode"),
                    "execution_status": exec_status,
                    "normalization_applied": analysis.normalization_applied,
                    "authority": "signal_only",
                },
            )
        )
        if exec_status == "executed":
            supporting_ids.append(morph_id)

    findings: list[AuditFinding] = []
    unknowns: list[UnknownItem] = []
    human_decisions: list[HumanDecisionItem] = []
    reason_text = ", ".join(reason_codes) if reason_codes else eval_state

    if eval_state == "satisfied":
        ob_state = ObligationState.SATISFIED
        finality = Finality.TERMINAL
        disposition = Disposition.PASS
    elif eval_state == "not_applicable":
        ob_state = ObligationState.NOT_APPLICABLE
        finality = Finality.TERMINAL
        disposition = Disposition.PASS
    elif eval_state == "gap":
        ob_state = ObligationState.REFUTED
        finality = Finality.TERMINAL
        disposition = Disposition.WARN
        findings.append(
            AuditFinding(
                finding_id="finding.direction-binding.gap",
                rule_id=_safe_id(rule_id, "rule"),
                severity=Severity.MAJOR,
                category="ambiguity",
                message="A direction-open expression lacks an explicit, directly attached direction.",
                suggested_fix="Explicitly specify the direction attached directly to the same target and operation.",
                spans=analysis.original_spans,
                evidence_ids=tuple(supporting_ids),
                non_application_conditions=(
                    "Quoted, historical, hypothetical, or negated mentions are excluded.",
                ),
                needs_human_decision=True,
            )
        )
        unknowns.append(
            UnknownItem(
                unknown_id="unknown.direction.unspecified",
                question="Which explicit direction should govern this target and operation?",
                reason=reason_text,
                blocking=True,
                owner="human",
                related_obligation_ids=("ob.direction-binding.primary",),
            )
        )
        human_decisions.append(
            HumanDecisionItem(
                decision_id="decision.direction.specify",
                prompt="Confirm the intended traversal/ordering direction without inferring from convention.",
                options=("specify_direction", "mark_not_applicable", "defer"),
                reason=reason_text,
                blocking=True,
            )
        )
    elif eval_state == "conflict":
        ob_state = ObligationState.CONFLICT
        finality = Finality.TERMINAL
        disposition = Disposition.BLOCK
        findings.append(
            AuditFinding(
                finding_id="finding.direction-binding.conflict",
                rule_id=_safe_id(rule_id, "rule"),
                severity=Severity.BLOCKER,
                category="consistency",
                message="Conflicting direction constraints are attached to the same target and operation.",
                suggested_fix="Remove or disambiguate the contradictory direction specifications.",
                spans=analysis.original_spans,
                evidence_ids=tuple(supporting_ids),
                needs_human_decision=True,
            )
        )
        human_decisions.append(
            HumanDecisionItem(
                decision_id="decision.direction.resolve-conflict",
                prompt="Resolve the conflicting direction specifications.",
                options=("choose_single_direction", "request_revision", "defer"),
                reason=reason_text,
                blocking=True,
            )
        )
    elif eval_state == "invalid":
        ob_state = ObligationState.INVALID
        finality = Finality.INVALID
        disposition = Disposition.BLOCK
        findings.append(
            AuditFinding(
                finding_id="finding.direction-binding.invalid",
                rule_id=_safe_id(rule_id, "rule"),
                severity=Severity.BLOCKER,
                category="provider",
                message=f"Direction-binding evaluation could not complete validly ({reason_text}).",
                suggested_fix="Verify morphology provider identity, version, split mode, and full span coverage.",
                evidence_ids=tuple(supporting_ids),
            )
        )
    else:
        # indeterminate (e.g., successor_selection_outside_registry or morphology not configured)
        ob_state = ObligationState.UNPROVED
        finality = Finality.PROVISIONAL
        disposition = Disposition.WARN
        unknown_id = "unknown.direction.indeterminate"
        unknowns.append(
            UnknownItem(
                unknown_id=unknown_id,
                question="What direction, if any, does the source specify for this operation?",
                reason=reason_text,
                blocking=True,
                owner="unassigned",
                related_obligation_ids=("ob.direction-binding.primary",),
            )
        )
        # A location identifies the question. It neither proves a direction
        # nor assigns a reviewer or a next action.
        for index, span in enumerate(analysis.original_spans):
            evidence.append(
                EvidenceItem(
                    evidence_id=f"ev.direction.indeterminate.{index}",
                    tier=EvidenceTier.STRUCTURED_DOC,
                    summary="Original expression with an indeterminate direction",
                    source_ref=f"input:{subject.subject_id}",
                    span=span,
                    metadata={"unknown_id": unknown_id},
                )
            )

    obligations = (
        ObligationVerdict(
            obligation_id="ob.direction-binding.primary",
            description="Every direction-open expression must bind exactly one explicit direction to the same target and operation.",
            state=ob_state,
            finality=finality,
            required_min_tier=EvidenceTier.NLP_SIGNAL,
            blocking=True,
            supporting_evidence_ids=tuple(supporting_ids) if ob_state == ObligationState.SATISFIED else (),
            contradicting_evidence_ids=(
                tuple(supporting_ids)
                if ob_state in {ObligationState.REFUTED, ObligationState.CONFLICT}
                else ()
            ),
            reason=reason_text,
            rule_id=_safe_id(rule_id, "rule"),
        ),
    )

    return build_audit_envelope(
        audit_kind="direction-binding",
        subject=subject,
        obligations=obligations,
        evidence=evidence,
        findings=findings,
        unknowns=unknowns,
        human_decisions_required=human_decisions,
        disposition=disposition,
        limitations=_DIRECTION_LIMITATIONS,
        recorded_at=recorded_at,
    )


__all__ = ["audit_direction_binding_v2"]
