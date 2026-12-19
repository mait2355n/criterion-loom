"""Repair-cycle before/after verification and lifecycle trace with invalidation propagation."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import datetime
from pathlib import Path
from typing import Any

from semantic_guard.core.envelope import build_audit_envelope, validate_audit_envelope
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

from ._projection import safe_stable_id
from .formal_claims import audit_invalidation_v2


def _parse_ts(raw: str) -> datetime:
    normalized = raw[:-1] + "+00:00" if raw.endswith(("Z", "z")) else raw
    return datetime.fromisoformat(normalized)


def audit_repair_cycle_v2(
    before_envelope: Mapping[str, Any],
    after_envelope: Mapping[str, Any],
    *,
    repair_note: str = "",
    recorded_at: str | None = None,
) -> dict[str, Any]:
    """Compare two sealed audit envelopes and reject omitted or regressed obligations."""
    before = validate_audit_envelope(before_envelope)
    after = validate_audit_envelope(after_envelope)

    before_obs = {item["obligation_id"]: item for item in before["obligations"]}
    after_obs = {item["obligation_id"]: item for item in after["obligations"]}

    resolved: list[str] = []
    regressed: list[str] = []
    persisted: list[str] = []
    omitted: list[str] = []
    maintained: list[str] = []

    for oid in sorted(before_obs):
        b_state = before_obs[oid]["state"]
        if oid not in after_obs:
            omitted.append(oid)
            continue
        a_state = after_obs[oid]["state"]
        if b_state != ObligationState.SATISFIED.value and a_state == ObligationState.SATISFIED.value:
            resolved.append(oid)
        elif b_state == ObligationState.SATISFIED.value and a_state != ObligationState.SATISFIED.value:
            regressed.append(oid)
        elif b_state != ObligationState.SATISFIED.value and a_state != ObligationState.SATISFIED.value:
            persisted.append(oid)
        else:
            maintained.append(oid)

    if omitted:
        repair_effect = "invalid_omission"
    elif regressed:
        repair_effect = "regressed"
    elif resolved and not persisted:
        repair_effect = "improved"
    elif persisted:
        repair_effect = "unchanged"
    else:
        repair_effect = "improved" if maintained else "unchanged"

    pair_digest = sha256_canonical(
        {
            "before_digest": before["envelope_digest"]["value"],
            "after_digest": after["envelope_digest"]["value"],
            "repair_note": repair_note,
        }
    )
    ev = EvidenceItem(
        evidence_id="ev.repair.comparison",
        tier=EvidenceTier.STRUCTURED_DOC,
        summary=f"Before/after obligation transition comparison ({repair_effect})",
        source_ref=f"repair:{before['audit_id']}->{after['audit_id']}",
        digest=ContentDigest(value=pair_digest),
        metadata={
            "repair_effect": repair_effect,
            "resolved": resolved,
            "regressed": regressed,
            "persisted": persisted,
            "omitted": omitted,
            "maintained": maintained,
            "repair_note": repair_note,
        },
    )

    findings: list[AuditFinding] = []
    unknowns: list[UnknownItem] = []
    human_decisions: list[HumanDecisionItem] = []
    obligations: list[ObligationVerdict] = []

    obligations.append(
        ObligationVerdict(
            obligation_id="ob.repair.no-obligation-omission",
            description="A repair re-audit must not drop obligations that existed before the repair.",
            state=ObligationState.REFUTED if omitted else ObligationState.SATISFIED,
            finality=Finality.TERMINAL,
            required_min_tier=EvidenceTier.STRUCTURED_DOC,
            blocking=True,
            supporting_evidence_ids=() if omitted else (ev.evidence_id,),
            contradicting_evidence_ids=(ev.evidence_id,) if omitted else (),
            reason=f"Omitted obligation(s): {omitted}" if omitted else "All prior obligations retained.",
            rule_id="repair.omitted_obligation",
        )
    )
    if omitted:
        findings.append(
            AuditFinding(
                finding_id="finding.repair.omitted-obligations",
                rule_id="repair.omitted_obligation",
                severity=Severity.BLOCKER,
                category="repair-integrity",
                message=f"Prior obligation(s) disappeared in the post-repair audit: {omitted}",
                suggested_fix="Re-run the same audit checks so removed findings are not mistaken for repairs.",
                evidence_ids=(ev.evidence_id,),
                needs_human_decision=True,
            )
        )

    obligations.append(
        ObligationVerdict(
            obligation_id="ob.repair.no-regression",
            description="Previously satisfied obligations must not regress after a repair.",
            state=ObligationState.REFUTED if regressed else ObligationState.SATISFIED,
            finality=Finality.TERMINAL,
            required_min_tier=EvidenceTier.STRUCTURED_DOC,
            blocking=True,
            supporting_evidence_ids=() if regressed else (ev.evidence_id,),
            contradicting_evidence_ids=(ev.evidence_id,) if regressed else (),
            reason=f"Regressed obligation(s): {regressed}" if regressed else "No regressions detected.",
            rule_id="repair.regression",
        )
    )
    if regressed:
        findings.append(
            AuditFinding(
                finding_id="finding.repair.regressed-obligations",
                rule_id="repair.regression",
                severity=Severity.BLOCKER,
                category="repair-integrity",
                message=f"Previously satisfied obligation(s) regressed: {regressed}",
                suggested_fix="Fix the regression and re-audit before declaring the repair complete.",
                evidence_ids=(ev.evidence_id,),
                needs_human_decision=True,
            )
        )

    if persisted:
        obligations.append(
            ObligationVerdict(
                obligation_id="ob.repair.all-issues-resolved",
                description="All unresolved pre-repair obligations should reach satisfied state.",
                state=ObligationState.UNPROVED,
                finality=Finality.PROVISIONAL,
                required_min_tier=EvidenceTier.STRUCTURED_DOC,
                blocking=True,
                reason=f"Persisting unresolved obligation(s): {persisted}",
                rule_id="repair.persisting_issue",
            )
        )
        unknowns.append(
            UnknownItem(
                unknown_id="unknown.repair.persisting",
                question="Are the persisting obligations intentionally deferred or still awaiting fixes?",
                reason=f"persisted={persisted}",
                blocking=True,
                owner="human",
                related_obligation_ids=("ob.repair.all-issues-resolved",),
            )
        )
    else:
        obligations.append(
            ObligationVerdict(
                obligation_id="ob.repair.all-issues-resolved",
                description="All unresolved pre-repair obligations should reach satisfied state.",
                state=ObligationState.SATISFIED if not (omitted or regressed) else ObligationState.UNPROVED,
                finality=Finality.TERMINAL if not (omitted or regressed) else Finality.PROVISIONAL,
                required_min_tier=EvidenceTier.STRUCTURED_DOC,
                blocking=True,
                supporting_evidence_ids=(ev.evidence_id,) if not (omitted or regressed) else (),
                reason="No persisting unresolved obligations." if not (omitted or regressed) else "Blocked by omission or regression.",
                rule_id="repair.persisting_issue",
            )
        )

    if omitted or regressed:
        disposition = Disposition.BLOCK
        human_decisions.append(
            HumanDecisionItem(
                decision_id="decision.repair.reject-incomplete",
                prompt="Review the omitted or regressed obligations before accepting this repair cycle.",
                options=("request_revision", "defer"),
                reason=f"repair_effect={repair_effect}",
                blocking=True,
            )
        )
    elif persisted:
        disposition = Disposition.WARN
    else:
        disposition = Disposition.PASS

    return build_audit_envelope(
        audit_kind="repair-cycle",
        subject=SubjectRef(
            subject_id=f"repair.{pair_digest[:24]}",
            subject_kind="repair-cycle",
            digest=ContentDigest(value=pair_digest),
            label=f"{before['audit_id']} -> {after['audit_id']}",
        ),
        obligations=obligations,
        evidence=(ev,),
        findings=findings,
        unknowns=unknowns,
        human_decisions_required=human_decisions,
        disposition=disposition,
        limitations=(
            "Comparison is strictly bounded to the supplied before and after audit envelopes.",
            "Improved transition status is not proof of overall field repair effectiveness or human acceptance.",
        ),
        recorded_at=recorded_at,
    )


def audit_lifecycle_trace_v2(
    stages: Mapping[str, Mapping[str, Any]],
    *,
    dependency_edges: Sequence[tuple[str, str]] = (),
    changed_stages: Sequence[str] = (),
    use_lean: bool = True,
    force_source: bool = False,
    cache_root: Path | None = None,
    elan_home: Path | None = None,
    recorded_at: str | None = None,
) -> dict[str, Any]:
    """Validate stage envelopes and propagate conservative reverse-dependency invalidation."""
    verified_stages: dict[str, dict[str, Any]] = {}
    for stage_name, raw_env in sorted(stages.items()):
        verified_stages[str(stage_name)] = validate_audit_envelope(raw_env)

    trace_digest = sha256_canonical(
        {
            "stages": {k: v["envelope_digest"]["value"] for k, v in verified_stages.items()},
            "edges": [[str(u), str(v)] for u, v in dependency_edges],
            "changed": [str(item) for item in changed_stages],
        }
    )

    ev = EvidenceItem(
        evidence_id="ev.trace.stages",
        tier=EvidenceTier.STRUCTURED_DOC,
        summary=f"Validated {len(verified_stages)} lifecycle stage envelope(s)",
        source_ref="lifecycle-trace:stages",
        digest=ContentDigest(value=trace_digest),
        metadata={
            "stage_dispositions": {k: v["disposition"] for k, v in verified_stages.items()},
            "stage_recorded_at": {k: v["recorded_at"] for k, v in verified_stages.items()},
        },
    )

    invalidated_targets: list[str] = []
    stale_targets: list[str] = []
    findings: list[AuditFinding] = []
    unknowns: list[UnknownItem] = []
    human_decisions: list[HumanDecisionItem] = []
    obligations: list[ObligationVerdict] = []

    if changed_stages:
        inv_env = audit_invalidation_v2(
            dependency_edges,
            changed_stages,
            use_lean=use_lean,
            force_source=force_source,
            cache_root=cache_root,
            elan_home=elan_home,
            recorded_at=recorded_at,
        )
        invalidated_targets = list(inv_env["governance"]["invalidated_targets"])
        changed_set = set(changed_stages)
        changed_times = [
            _parse_ts(verified_stages[name]["recorded_at"])
            for name in changed_stages
            if name in verified_stages
        ]
        latest_change_ts = max(changed_times) if changed_times else None
        for target in invalidated_targets:
            if target in changed_set or target not in verified_stages:
                continue
            target_ts = _parse_ts(verified_stages[target]["recorded_at"])
            if latest_change_ts is not None and target_ts < latest_change_ts:
                stale_targets.append(target)

        if stale_targets:
            findings.append(
                AuditFinding(
                    finding_id="finding.trace.stale-downstream",
                    rule_id="trace.stale_downstream_stage",
                    severity=Severity.BLOCKER,
                    category="invalidation",
                    message=f"Downstream stage(s) are older than updated upstream stage(s): {stale_targets}",
                    suggested_fix="Re-run audits for all invalidated downstream stages before finalizing.",
                    evidence_ids=(ev.evidence_id,),
                    needs_human_decision=True,
                )
            )
            human_decisions.append(
                HumanDecisionItem(
                    decision_id="decision.trace.requalify",
                    prompt="Re-audit invalidated downstream stages before accepting the lifecycle trace.",
                    options=("requalify_stages", "defer"),
                    reason=f"stale_targets={stale_targets}",
                    blocking=True,
                )
            )
        obligations.append(
            ObligationVerdict(
                obligation_id="ob.trace.requalification",
                description="All downstream stages affected by upstream changes must be re-audited.",
                state=ObligationState.REFUTED if stale_targets else ObligationState.SATISFIED,
                finality=Finality.TERMINAL,
                required_min_tier=EvidenceTier.STRUCTURED_DOC,
                blocking=True,
                supporting_evidence_ids=() if stale_targets else (ev.evidence_id,),
                contradicting_evidence_ids=(ev.evidence_id,) if stale_targets else (),
                reason=(
                    f"Stale downstream stage(s): {stale_targets}"
                    if stale_targets
                    else "All invalidated downstream stages are up to date."
                ),
                rule_id="trace.stale_downstream_stage",
            )
        )

    blocked_stages = [k for k, v in verified_stages.items() if v["disposition"] == "block"]
    warned_stages = [k for k, v in verified_stages.items() if v["disposition"] == "warn"]
    for stage_name, env in verified_stages.items():
        for unk in env.get("unknowns") or ():
            unknowns.append(
                UnknownItem(
                    unknown_id=safe_stable_id(f"unknown.trace.{stage_name}.{unk['unknown_id']}", "unknown"),
                    question=f"[{stage_name}] {unk['question']}",
                    reason=str(unk.get("reason", "")),
                    blocking=bool(unk.get("blocking", False)),
                    owner=str(unk.get("owner", "human")),
                    related_obligation_ids=("ob.trace.stage-health",),
                )
            )

    if blocked_stages:
        health_state = ObligationState.REFUTED
        health_reason = f"Blocked stage(s): {blocked_stages}"
    elif warned_stages:
        health_state = ObligationState.UNPROVED
        health_reason = f"Warning stage(s): {warned_stages}"
    elif verified_stages:
        health_state = ObligationState.SATISFIED
        health_reason = "All stage envelopes report pass disposition."
    else:
        health_state = ObligationState.UNPROVED
        health_reason = "No stage envelopes supplied."

    obligations.append(
        ObligationVerdict(
            obligation_id="ob.trace.stage-health",
            description="Every audited lifecycle stage must resolve blocking issues before closure.",
            state=health_state,
            finality=Finality.TERMINAL if health_state in {ObligationState.SATISFIED, ObligationState.REFUTED} else Finality.PROVISIONAL,
            required_min_tier=EvidenceTier.STRUCTURED_DOC,
            blocking=True,
            supporting_evidence_ids=(ev.evidence_id,) if health_state == ObligationState.SATISFIED else (),
            contradicting_evidence_ids=(ev.evidence_id,) if health_state == ObligationState.REFUTED else (),
            reason=health_reason,
        )
    )

    if any(ob.blocking and ob.state == ObligationState.REFUTED for ob in obligations):
        disposition = Disposition.BLOCK
    elif any(ob.blocking and ob.state == ObligationState.UNPROVED for ob in obligations):
        disposition = Disposition.WARN
    else:
        disposition = Disposition.PASS

    return build_audit_envelope(
        audit_kind="lifecycle-trace",
        subject=SubjectRef(
            subject_id=f"trace.{trace_digest[:24]}",
            subject_kind="lifecycle-trace",
            digest=ContentDigest(value=trace_digest),
            label=f"{len(verified_stages)} stage(s)",
        ),
        obligations=obligations,
        evidence=(ev,),
        findings=findings,
        unknowns=unknowns,
        human_decisions_required=human_decisions,
        governance=GovernanceState(invalidated_targets=tuple(invalidated_targets)),
        disposition=disposition,
        limitations=(
            "Invalidation relies on explicitly supplied dependency edges and recorded_at timestamps.",
            "A green lifecycle trace does not constitute human acceptance.",
        ),
        recorded_at=recorded_at,
    )


__all__ = [
    "audit_lifecycle_trace_v2",
    "audit_repair_cycle_v2",
]
