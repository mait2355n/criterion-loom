"""Unified v2 audit wrappers connected to the integrated Lean 4 kernel."""

from __future__ import annotations

from collections import deque
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from semantic_guard.core.envelope import build_audit_envelope
from semantic_guard.core.models import (
    AuditFinding,
    ContentDigest,
    Disposition,
    EvidenceItem,
    EvidenceTier,
    Finality,
    GovernanceState,
    HumanDecisionItem,
    ObligationState,
    ObligationVerdict,
    Severity,
    SubjectRef,
    UnknownItem,
)
from semantic_guard.core.strict_schema import sha256_canonical
from semantic_guard.formal import KernelError, KernelUnavailableError, run_kernel

from .decision_source import SourceCheck, check_decision_sources
from .production_contract import validate_production_input, validate_production_output


def _compute_invalidation_closure(
    edges: Sequence[tuple[str, str]],
    changed: Sequence[str],
) -> list[str]:
    """Pure Python mirror of ``Epistemic.Invalidation.invalidated``."""
    adjacency: dict[str, list[str]] = {}
    for src, dst in edges:
        adjacency.setdefault(src, []).append(dst)

    visited: set[str] = set()
    queue: deque[str] = deque()
    for node in changed:
        if node not in visited:
            visited.add(node)
            queue.append(node)
    while queue:
        current = queue.popleft()
        for nxt in adjacency.get(current, ()):
            if nxt not in visited:
                visited.add(nxt)
                queue.append(nxt)
    return sorted(visited)


def _kernel_failure_reason(error: KernelError) -> str:
    return "formal_kernel_unavailable" if isinstance(error, KernelUnavailableError) else "kernel_execution_failed"


def _kernel_failure_envelope(
    *,
    audit_kind: str,
    subject_kind: str,
    payload: Mapping[str, Any],
    obligation_id: str,
    description: str,
    reason: str,
    recorded_at: str | None = None,
) -> dict[str, Any]:
    if reason == "kernel_execution_failed":
        suffix = "kernel-execution-failed"
        question = f"Check the Lean build and execution with a known {audit_kind} example, then retry this audit."
        limitation = "Lean kernel execution failed; this audit remains unproved."
    else:
        suffix = "kernel-unavailable"
        question = "Re-run with the pinned Lean 4.36.0 kernel to formally verify this check."
        limitation = "Lean 4.36.0 kernel was unavailable; this audit fails closed as unproved."
    digest = sha256_canonical(dict(payload))
    return build_audit_envelope(
        audit_kind=audit_kind,
        subject=SubjectRef(
            subject_id=f"{subject_kind}.{digest[:24]}",
            subject_kind=subject_kind,
            digest=ContentDigest(value=digest),
        ),
        obligations=(
            ObligationVerdict(
                obligation_id=obligation_id,
                description=description,
                state=ObligationState.UNPROVED,
                finality=Finality.PROVISIONAL,
                required_min_tier=EvidenceTier.FORMAL_LEAN,
                blocking=True,
                reason=reason,
            ),
        ),
        unknowns=(
            UnknownItem(
                unknown_id=f"unknown.{subject_kind}.{suffix}",
                question=question,
                reason=reason,
                blocking=True,
                owner="operator",
                related_obligation_ids=(obligation_id,),
            ),
        ),
        disposition=Disposition.WARN,
        limitations=(
            limitation,
            "No claim or dependency result was silently marked as satisfied.",
        ),
        recorded_at=recorded_at,
    )


_CLAIM_DESCRIPTION = "Claim withdrawals, corrections, and references must remain formally consistent."
_READING_LIMIT = (
    "Japanese source alignment is a bounded NLP signal. Lean checks the supplied transitions, "
    "not the interpretation, speaker identity or completeness of the source."
)


def _no_decision_replay(
    subject: SubjectRef, check: SourceCheck, reason: str, recorded_at: str | None
) -> dict[str, Any]:
    """Keep text evidence available without attributing a decision to a failed replay."""
    unknowns = list(check.unknowns())
    if check.can_replay:
        unknowns.append(
            UnknownItem(
                unknown_id="unknown.claim-scope.replay",
                question="Can the decision program be checked by the pinned Lean kernel?",
                reason=reason,
                blocking=True,
                owner="operator",
                related_obligation_ids=("ob.claim-scope.formal-check",),
            )
        )
    return build_audit_envelope(
        audit_kind="claim-scope",
        subject=subject,
        evidence=(check.evidence(),),
        obligations=(
            ObligationVerdict(
                obligation_id="ob.claim-scope.formal-check",
                description=_CLAIM_DESCRIPTION,
                state=ObligationState.UNPROVED,
                finality=Finality.PROVISIONAL,
                required_min_tier=EvidenceTier.FORMAL_LEAN,
                blocking=True,
                reason=reason,
            ),
            check.obligation(),
        ),
        findings=check.findings(),
        unknowns=unknowns,
        limitations=(_READING_LIMIT, "No decision replay is available for this input."),
        recorded_at=recorded_at,
    )


def audit_claim_scope_v2(
    payload: Mapping[str, Any],
    *,
    force_source: bool = False,
    cache_root: Path | None = None,
    elan_home: Path | None = None,
    recorded_at: str | None = None,
) -> dict[str, Any]:
    """Check the source of decision frames, then replay using the unified Lean kernel."""
    check = check_decision_sources(payload)
    digest = sha256_canonical(dict(payload))
    subject = SubjectRef(
        subject_id=f"claim-scope.{digest[:24]}",
        subject_kind="claim-scope",
        digest=ContentDigest(value=digest),
    )
    if check is not None and not check.can_replay:
        return _no_decision_replay(subject, check, "source_check_withheld", recorded_at)
    try:
        res = run_kernel(
            "claim_scope",
            {"reviews": check.reviews} if check is not None else payload,
            force_source=force_source,
            cache_root=cache_root,
            elan_home=elan_home,
        )
    except KernelError as error:
        reason = _kernel_failure_reason(error)
        if check is not None:
            return _no_decision_replay(subject, check, reason, recorded_at)
        return _kernel_failure_envelope(
            audit_kind="claim-scope",
            subject_kind="claim-scope",
            payload=payload,
            obligation_id="ob.claim-scope.formal-check",
            description=_CLAIM_DESCRIPTION,
            reason=reason,
            recorded_at=recorded_at,
        )

    out = res.output
    ev = EvidenceItem(
        evidence_id="ev.lean.claim-scope",
        tier=EvidenceTier.FORMAL_LEAN,
        summary=f"Lean 4 claim_scope evaluation ({res.mode})",
        source_ref=f"lean-kernel:{res.fingerprint[:16]}",
        digest=ContentDigest(value=res.fingerprint),
        metadata={"mode": res.mode, "fingerprint": res.fingerprint, "kernel_output": out},
    )

    consistent = bool(out.get("consistent", True))
    broken_links = list(out.get("broken_links") or ())
    held_items = list(out.get("held") or ())
    uncertain_claims = [
        item
        for item in (out.get("claims") or ())
        if isinstance(item, Mapping) and item.get("state") == "uncertain"
    ]
    # Interpret Lean's per-edition assessments, including subjects omitted
    # from the caller's projection. An explicit hold is a valid reading.
    conflicts = disputes = partial = 0
    for rev in out.get("reviews") or ():
        if rev.get("consistent") is False:
            consistent = False
        held_items.extend(rev.get("held") or ())
        partial += rev.get("through_end") is False
        for row in rev.get("assessments") or ():
            conflicts += "conflict" in row["reasons"]
            disputes += "differentMatter" in row["reasons"]

    findings: list[AuditFinding] = []
    unknowns: list[UnknownItem] = []
    human_decisions: list[HumanDecisionItem] = []

    if not consistent or broken_links:
        state = ObligationState.REFUTED
        finality = Finality.TERMINAL
        findings.append(
            AuditFinding(
                finding_id="finding.claim-scope.inconsistent",
                rule_id="claim_scope.formal_consistency",
                severity=Severity.BLOCKER,
                category="consistency",
                message=f"Claim scope consistency check failed (broken_links={len(broken_links)}).",
                suggested_fix="Inspect broken references, speaker attribution, and ordering of edits.",
                evidence_ids=(ev.evidence_id,),
                needs_human_decision=True,
            )
        )
    elif held_items or uncertain_claims or conflicts or partial:
        state = ObligationState.UNPROVED
        finality = Finality.PROVISIONAL
        questions = []
        if partial:
            questions.append(("partial-history", "Is the remainder of the decision history available?"))
        if conflicts:
            questions.append(
                (
                    "conflicting-votes",
                    "Which of the opposing current decisions applies to the same subject and version?",
                )
            )
        if held_items or uncertain_claims:
            questions.append(
                (
                    "ambiguous-target",
                    "The ordinal and description disagree. Which decision and edition were intended?"
                    if disputes
                    else "Which prior statement or subject is the intended target of the withdrawal/correction?",
                )
            )
        for kind, question in questions:
            unknowns.append(
                UnknownItem(
                    unknown_id=f"unknown.claim-scope.{kind}",
                    question=question,
                    reason=f"held={len(held_items)}, uncertain={len(uncertain_claims)}, conflicts={conflicts}, partial={partial}",
                    blocking=True,
                    owner="human",
                    related_obligation_ids=("ob.claim-scope.formal-check",),
                )
            )
        human_decisions.append(
            HumanDecisionItem(
                decision_id="decision.claim-scope.clarify-target",
                prompt=" ".join(question for _, question in questions),
                options=("clarify_target", "defer"),
                reason="Multiple or incomplete candidates in the replayed history.",
                blocking=True,
            )
        )
    else:
        state = ObligationState.SATISFIED
        finality = Finality.TERMINAL

    formal = ObligationVerdict(
        obligation_id="ob.claim-scope.formal-check",
        description=_CLAIM_DESCRIPTION,
        state=state,
        finality=finality,
        required_min_tier=EvidenceTier.FORMAL_LEAN,
        blocking=True,
        supporting_evidence_ids=(ev.evidence_id,) if state == ObligationState.SATISFIED else (),
        contradicting_evidence_ids=(ev.evidence_id,) if state == ObligationState.REFUTED else (),
        reason="consistent" if state == ObligationState.SATISFIED else state.value,
    )
    if check is not None:
        unknowns.extend(check.unknowns())
    return build_audit_envelope(
        audit_kind="claim-scope",
        subject=subject,
        obligations=(formal, check.obligation()) if check is not None else (formal,),
        evidence=(ev, check.evidence()) if check is not None else (ev,),
        findings=findings,
        unknowns=unknowns,
        human_decisions_required=human_decisions,
        limitations=(
            _READING_LIMIT
            if check is not None
            else "Lean verifies supplied relations and references only; it does not establish factual truth of source documents.",
        ),
        recorded_at=recorded_at,
    )


def audit_production_v2(
    payload: Mapping[str, Any],
    *,
    force_source: bool = False,
    cache_root: Path | None = None,
    elan_home: Path | None = None,
    recorded_at: str | None = None,
) -> dict[str, Any]:
    """Run ``production`` impact/origin check on the unified Lean 4 kernel."""
    validate_production_input(payload)
    try:
        res = run_kernel(
            "production",
            payload,
            force_source=force_source,
            cache_root=cache_root,
            elan_home=elan_home,
        )
        validate_production_output(payload, res.output)
    except KernelError as error:
        return _kernel_failure_envelope(
            audit_kind="production",
            subject_kind="production-decision",
            payload=payload,
            obligation_id="ob.production.formal-check",
            description="Shared origins, omitted downstream uses, and undeclared dependencies must be surfaced.",
            reason=_kernel_failure_reason(error),
            recorded_at=recorded_at,
        )

    out = res.output
    digest = sha256_canonical(dict(payload))
    ev = EvidenceItem(
        evidence_id="ev.lean.production",
        tier=EvidenceTier.FORMAL_LEAN,
        summary=f"Lean 4 production provenance and impact analysis ({res.mode})",
        source_ref=f"lean-kernel:{res.fingerprint[:16]}",
        digest=ContentDigest(value=res.fingerprint),
        metadata={"mode": res.mode, "fingerprint": res.fingerprint, "kernel_output": out},
    )

    usage = out["usage"]
    missing_uses = usage["missing"]
    probe_only = usage["probe_only"]
    shared_checks: list[str] = []
    unknown_checks: list[str] = []
    for claim in out["claims"]:
        for check in claim["checks"]:
            if check["relation"] == "shared":
                shared_checks.append(f"{claim['id']}:{check['id']}")
            elif check["relation"] == "unknown":
                unknown_checks.append(f"{claim['id']}:{check['id']}")

    findings: list[AuditFinding] = []
    unknowns: list[UnknownItem] = []
    if missing_uses:
        findings.append(
            AuditFinding(
                finding_id="finding.production.missing-uses",
                rule_id="production.usage.missing",
                severity=Severity.MAJOR,
                category="traceability",
                message=f"Observed downstream use(s) missing from declared register: {missing_uses}",
                suggested_fix="Record all observed downstream uses before closing the change.",
                evidence_ids=(ev.evidence_id,),
            )
        )
    if shared_checks:
        findings.append(
            AuditFinding(
                finding_id="finding.production.shared-origin",
                rule_id="production.origin.shared",
                severity=Severity.MAJOR,
                category="independence",
                message=f"Check(s) share an upstream source with the claim under review: {shared_checks}",
                suggested_fix="Obtain an independent check or explicitly record the residual shared-error risk.",
                evidence_ids=(ev.evidence_id,),
                needs_human_decision=True,
            )
        )
    if probe_only or unknown_checks:
        unknowns.append(
            UnknownItem(
                unknown_id="unknown.production.dependencies",
                question="Are probe-only links or unknown origin checks material to this decision?",
                reason=f"probe_only={len(probe_only)}, unknown_origin={len(unknown_checks)}",
                blocking=True,
                owner="human",
                related_obligation_ids=("ob.production.formal-check",),
            )
        )

    if missing_uses or shared_checks:
        state = ObligationState.REFUTED
        finality = Finality.TERMINAL
        disposition = Disposition.WARN
    elif probe_only or unknown_checks:
        state = ObligationState.UNPROVED
        finality = Finality.PROVISIONAL
        disposition = Disposition.WARN
    else:
        state = ObligationState.SATISFIED
        finality = Finality.TERMINAL
        disposition = Disposition.PASS

    return build_audit_envelope(
        audit_kind="production",
        subject=SubjectRef(
            subject_id=f"production.{digest[:24]}",
            subject_kind="production-decision",
            digest=ContentDigest(value=digest),
        ),
        obligations=(
            ObligationVerdict(
                obligation_id="ob.production.formal-check",
                description="Shared origins, omitted downstream uses, and undeclared dependencies must be surfaced.",
                state=state,
                finality=finality,
                required_min_tier=EvidenceTier.FORMAL_LEAN,
                blocking=True,
                supporting_evidence_ids=(ev.evidence_id,) if state == ObligationState.SATISFIED else (),
                contradicting_evidence_ids=(ev.evidence_id,) if state == ObligationState.REFUTED else (),
                reason=state.value,
            ),
        ),
        evidence=(ev,),
        findings=findings,
        unknowns=unknowns,
        governance=GovernanceState(invalidated_targets=tuple(usage["review"])),
        disposition=disposition,
        limitations=(
            "Lean checks only declared/observed relations; unrecorded external uses remain out of scope.",
        ),
        recorded_at=recorded_at,
    )


def audit_invalidation_v2(
    edges: Sequence[tuple[str, str]],
    changed: Sequence[str],
    *,
    use_lean: bool = True,
    force_source: bool = False,
    cache_root: Path | None = None,
    elan_home: Path | None = None,
    recorded_at: str | None = None,
) -> dict[str, Any]:
    """Compute conservative reverse-dependency invalidation with formal or mirror backing."""
    payload = {
        "edges": [[str(u), str(v)] for u, v in edges],
        "changed": [str(item) for item in changed],
    }
    digest = sha256_canonical(payload)

    lean_used = False
    lean_mode = ""
    lean_fp = ""
    targets: list[str]
    if use_lean:
        try:
            res = run_kernel(
                "epistemic_invalidation",
                payload,
                force_source=force_source,
                cache_root=cache_root,
                elan_home=elan_home,
            )
            targets = sorted(str(item) for item in (res.output.get("invalidated") or ()))
            lean_used = True
            lean_mode = res.mode
            lean_fp = res.fingerprint
        except (KernelUnavailableError, KernelError):
            targets = _compute_invalidation_closure(edges, changed)
    else:
        targets = _compute_invalidation_closure(edges, changed)

    evidence: list[EvidenceItem] = []
    obligations: list[ObligationVerdict] = []
    unknowns: list[UnknownItem] = []
    limitations: list[str] = [
        "Invalidation covers supplied dependency edges only; omitted dependencies are not discovered automatically.",
    ]

    if lean_used:
        ev = EvidenceItem(
            evidence_id="ev.lean.invalidation",
            tier=EvidenceTier.FORMAL_LEAN,
            summary=f"Lean 4 epistemic_invalidation closure ({lean_mode})",
            source_ref=f"lean-kernel:{lean_fp[:16]}",
            digest=ContentDigest(value=lean_fp),
            metadata={"mode": lean_mode, "invalidated_count": len(targets)},
        )
        evidence.append(ev)
        obligations.append(
            ObligationVerdict(
                obligation_id="ob.invalidation.formal-proof",
                description="All transitive dependents of changed nodes must be marked invalidated.",
                state=ObligationState.SATISFIED,
                finality=Finality.TERMINAL,
                required_min_tier=EvidenceTier.FORMAL_LEAN,
                blocking=True,
                supporting_evidence_ids=(ev.evidence_id,),
                reason="Computed and verified by the Lean 4 kernel.",
            )
        )
        disposition = Disposition.PASS
    else:
        ev = EvidenceItem(
            evidence_id="ev.python.invalidation-mirror",
            tier=EvidenceTier.STRUCTURED_DOC,
            summary="Pure-Python BFS mirror of Epistemic.Invalidation closure",
            source_ref="python:semantic_guard.audit.formal_claims",
            digest=ContentDigest(value=digest),
            metadata={"invalidated_count": len(targets), "lean_verified": False},
        )
        evidence.append(ev)
        obligations.append(
            ObligationVerdict(
                obligation_id="ob.invalidation.formal-proof",
                description="All transitive dependents of changed nodes must be marked invalidated.",
                state=ObligationState.UNPROVED,
                finality=Finality.PROVISIONAL,
                required_min_tier=EvidenceTier.FORMAL_LEAN,
                blocking=False,
                reason="Computed by Python BFS mirror; Lean 4 execution was not run.",
            )
        )
        unknowns.append(
            UnknownItem(
                unknown_id="unknown.invalidation.lean-not-executed",
                question="Has the invalidation closure been confirmed by the Lean 4 kernel?",
                reason="lean_not_executed",
                blocking=False,
                owner="operator",
                related_obligation_ids=("ob.invalidation.formal-proof",),
            )
        )
        limitations.append(
            "Pure-Python mirror was used; Lean 4 formal execution is unverified for this run."
        )
        disposition = Disposition.WARN

    return build_audit_envelope(
        audit_kind="invalidation",
        subject=SubjectRef(
            subject_id=f"invalidation.{digest[:24]}",
            subject_kind="dependency-graph",
            digest=ContentDigest(value=digest),
        ),
        obligations=obligations,
        evidence=evidence,
        unknowns=unknowns,
        governance=GovernanceState(invalidated_targets=tuple(targets)),
        disposition=disposition,
        limitations=limitations,
        recorded_at=recorded_at,
    )


__all__ = [
    "audit_claim_scope_v2",
    "audit_invalidation_v2",
    "audit_production_v2",
]
