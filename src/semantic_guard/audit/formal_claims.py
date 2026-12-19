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


def _unavailable_envelope(
    *,
    audit_kind: str,
    subject_kind: str,
    payload: Mapping[str, Any],
    obligation_id: str,
    description: str,
    reason: str,
    recorded_at: str | None = None,
) -> dict[str, Any]:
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
                unknown_id=f"unknown.{subject_kind}.kernel-unavailable",
                question="Re-run with the pinned Lean 4.36.0 kernel to formally verify this check.",
                reason=reason,
                blocking=True,
                owner="operator",
                related_obligation_ids=(obligation_id,),
            ),
        ),
        disposition=Disposition.WARN,
        limitations=(
            "Lean 4.36.0 kernel was unavailable; this audit fails closed as unproved.",
            "No claim or dependency result was silently marked as satisfied.",
        ),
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
    """Run ``claim_scope`` on the unified Lean 4 kernel and return a v2 envelope."""
    try:
        res = run_kernel(
            "claim_scope",
            payload,
            force_source=force_source,
            cache_root=cache_root,
            elan_home=elan_home,
        )
    except (KernelUnavailableError, KernelError):
        return _unavailable_envelope(
            audit_kind="claim-scope",
            subject_kind="claim-scope",
            payload=payload,
            obligation_id="ob.claim-scope.formal-check",
            description="Claim withdrawals, corrections, and references must remain formally consistent.",
            reason="formal_kernel_unavailable",
            recorded_at=recorded_at,
        )

    out = res.output
    digest = sha256_canonical(dict(payload))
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
    if "reviews" in out and isinstance(out["reviews"], list):
        for rev in out["reviews"]:
            if isinstance(rev, Mapping):
                if rev.get("consistent") is False:
                    consistent = False
                held_items.extend(rev.get("held") or ())

    findings: list[AuditFinding] = []
    unknowns: list[UnknownItem] = []
    human_decisions: list[HumanDecisionItem] = []

    if not consistent or broken_links:
        state = ObligationState.REFUTED
        finality = Finality.TERMINAL
        disposition = Disposition.BLOCK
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
    elif held_items or uncertain_claims:
        state = ObligationState.UNPROVED
        finality = Finality.PROVISIONAL
        disposition = Disposition.WARN
        unknowns.append(
            UnknownItem(
                unknown_id="unknown.claim-scope.ambiguous-target",
                question="Which prior statement or subject is the intended target of the withdrawal/correction?",
                reason=f"held={len(held_items)}, uncertain={len(uncertain_claims)}",
                blocking=True,
                owner="human",
                related_obligation_ids=("ob.claim-scope.formal-check",),
            )
        )
        human_decisions.append(
            HumanDecisionItem(
                decision_id="decision.claim-scope.clarify-target",
                prompt="Confirm the exact target of each held or uncertain claim update.",
                options=("clarify_target", "defer"),
                reason="Multiple or incomplete candidates detected by the Lean kernel.",
                blocking=True,
            )
        )
    else:
        state = ObligationState.SATISFIED
        finality = Finality.TERMINAL
        disposition = Disposition.PASS

    return build_audit_envelope(
        audit_kind="claim-scope",
        subject=SubjectRef(
            subject_id=f"claim-scope.{digest[:24]}",
            subject_kind="claim-scope",
            digest=ContentDigest(value=digest),
        ),
        obligations=(
            ObligationVerdict(
                obligation_id="ob.claim-scope.formal-check",
                description="Claim withdrawals, corrections, and references must remain formally consistent.",
                state=state,
                finality=finality,
                required_min_tier=EvidenceTier.FORMAL_LEAN,
                blocking=True,
                supporting_evidence_ids=(ev.evidence_id,) if state == ObligationState.SATISFIED else (),
                contradicting_evidence_ids=(ev.evidence_id,) if state == ObligationState.REFUTED else (),
                reason="consistent" if state == ObligationState.SATISFIED else state.value,
            ),
        ),
        evidence=(ev,),
        findings=findings,
        unknowns=unknowns,
        human_decisions_required=human_decisions,
        disposition=disposition,
        limitations=(
            "Lean verifies supplied relations and references only; it does not establish factual truth of source documents.",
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
    try:
        res = run_kernel(
            "production",
            payload,
            force_source=force_source,
            cache_root=cache_root,
            elan_home=elan_home,
        )
    except (KernelUnavailableError, KernelError):
        return _unavailable_envelope(
            audit_kind="production",
            subject_kind="production-decision",
            payload=payload,
            obligation_id="ob.production.formal-check",
            description="Shared origins, omitted downstream uses, and undeclared dependencies must be surfaced.",
            reason="formal_kernel_unavailable",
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

    usage = out.get("usage") if isinstance(out.get("usage"), Mapping) else {}
    missing_uses = list(usage.get("missing") or ())
    probe_only = list(usage.get("probe_only") or ())
    shared_checks: list[str] = []
    unknown_checks: list[str] = []
    for claim in out.get("claims") or ():
        if not isinstance(claim, Mapping):
            continue
        cid = str(claim.get("id", ""))
        for chk in claim.get("checks") or ():
            if not isinstance(chk, Mapping):
                continue
            rel = chk.get("relation")
            if rel == "shared":
                shared_checks.append(f"{cid}:{chk.get('id')}")
            elif rel == "unknown":
                unknown_checks.append(f"{cid}:{chk.get('id')}")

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

    invalidated = [str(item) for item in (usage.get("review") or ())]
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
        governance=GovernanceState(invalidated_targets=tuple(invalidated)),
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
