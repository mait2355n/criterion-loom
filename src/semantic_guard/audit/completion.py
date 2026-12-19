"""Evidence-backed completion audit separating self-report from observed execution receipts."""

from __future__ import annotations

import hashlib
from collections.abc import Mapping, Sequence
from datetime import datetime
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
from semantic_guard.evidence import receipt_to_evidence_item, verify_execution_receipt
from semantic_guard_workflow.finish_audit import finish_check
from semantic_guard_workflow.severity_profiles import apply_severity_profile

from ._projection import (
    derive_workflow_obligation,
    extract_workflow_items,
    safe_stable_id,
)


def _parse_rfc3339(timestamp: str) -> datetime:
    normalized = timestamp[:-1] + "+00:00" if timestamp.endswith(("Z", "z")) else timestamp
    return datetime.fromisoformat(normalized)


def audit_completion_v2(
    summary: str,
    *,
    evidence_text: str = "",
    receipts: Sequence[Mapping[str, Any]] = (),
    expected_git_head_sha: str | None = None,
    require_receipt: bool = False,
    context: str = "",
    strict: bool = True,
    profile: str = "default",
    recorded_at: str | None = None,
) -> dict[str, Any]:
    """Audit completion claims against verified ``observed_tool`` execution receipts.

    Self-reported claims in ``summary`` or ``evidence_text`` are always tagged
    ``self_report`` and can never satisfy ``ob.completion.observed-execution``.
    """
    combined = f"{summary}\n{evidence_text}".strip()
    digest = hashlib.sha256(combined.encode("utf-8")).hexdigest()

    self_ev_id = "ev.completion.self-report"
    evidence: list[EvidenceItem] = [
        EvidenceItem(
            evidence_id=self_ev_id,
            tier=EvidenceTier.SELF_REPORT,
            summary="Agent/author completion report text (cannot prove execution occurred)",
            source_ref="input:completion-report",
            digest=ContentDigest(value=digest),
        )
    ]
    findings: list[AuditFinding] = []
    unknowns: list[UnknownItem] = []
    human_decisions: list[HumanDecisionItem] = []
    obligations: list[ObligationVerdict] = []

    verified_entries: list[tuple[int, dict[str, Any], EvidenceItem]] = []
    for idx, raw_receipt in enumerate(receipts):
        verified = verify_execution_receipt(raw_receipt)
        ev_item = receipt_to_evidence_item(
            verified,
            evidence_id=safe_stable_id(f"ev.receipt.{idx}.{verified['receipt_id']}", "ev.receipt"),
        )
        evidence.append(ev_item)
        verified_entries.append((idx, verified, ev_item))

    # 1. Observed execution obligation (strictly requires verified observed_tool receipts)
    if not verified_entries:
        exec_support = ()
        if require_receipt:
            exec_state = ObligationState.REFUTED
            exec_finality = Finality.TERMINAL
            exec_contra = (self_ev_id,)
            exec_reason = "No verified execution receipts supplied while require_receipt=True."
            findings.append(
                AuditFinding(
                    finding_id="finding.completion.receipt-required",
                    rule_id="completion.execution.receipt_required",
                    severity=Severity.BLOCKER,
                    category="execution-evidence",
                    message="Execution receipts are mandatory, but none were supplied.",
                    suggested_fix="Run verification commands via `semantic-guard exec --out receipt.json -- <cmd>` and pass `--receipt receipt.json`.",
                    evidence_ids=(self_ev_id,),
                    needs_human_decision=True,
                )
            )
        else:
            exec_state = ObligationState.UNPROVED
            exec_finality = Finality.PROVISIONAL
            exec_contra = ()
            exec_reason = "No verified execution receipts supplied; self-report cannot satisfy execution."
        unknowns.append(
            UnknownItem(
                unknown_id="unknown.completion.no-receipts",
                question="Where are the verified execution receipts backing the completion claims?",
                reason="self_report_only",
                blocking=True,
                owner="human",
                related_obligation_ids=("ob.completion.observed-execution",),
            )
        )
    else:
        # Track the latest outcome per exact command tuple.
        latest_by_cmd: dict[tuple[str, ...], tuple[datetime, int, dict[str, Any], EvidenceItem]] = {}
        for idx, rec, ev_item in verified_entries:
            cmd_key = tuple(str(part) for part in rec["command"])
            ts = _parse_rfc3339(str(rec["finished_at"]))
            prev = latest_by_cmd.get(cmd_key)
            if prev is None or (ts, idx) >= (prev[0], prev[1]):
                latest_by_cmd[cmd_key] = (ts, idx, rec, ev_item)

        failed = [
            (rec, ev_item)
            for (_, _, rec, ev_item) in latest_by_cmd.values()
            if rec["timed_out"] or rec["exit_code"] != 0
        ]
        succeeded = [
            (rec, ev_item)
            for (_, _, rec, ev_item) in latest_by_cmd.values()
            if not rec["timed_out"] and rec["exit_code"] == 0
        ]

        if failed:
            exec_state = ObligationState.REFUTED
            exec_finality = Finality.TERMINAL
            exec_support = ()
            exec_contra = tuple(ev.evidence_id for _, ev in failed)
            exec_reason = f"{len(failed)} command(s) remain failed or timed out in latest receipt."
            for idx, (rec, ev_item) in enumerate(failed):
                cmd_label = " ".join(rec["command"][:5])
                status_label = "timed_out" if rec["timed_out"] else f"exit_code={rec['exit_code']}"
                findings.append(
                    AuditFinding(
                        finding_id=safe_stable_id(f"finding.completion.failed.{idx}", "finding"),
                        rule_id="completion.execution.failed_receipt",
                        severity=Severity.BLOCKER,
                        category="execution-evidence",
                        message=f"Latest execution receipt failed for `{cmd_label}` ({status_label}).",
                        suggested_fix="Fix the failure and re-run with receipt capture before claiming completion.",
                        evidence_ids=(ev_item.evidence_id,),
                        needs_human_decision=True,
                    )
                )
        else:
            exec_state = ObligationState.SATISFIED
            exec_finality = Finality.TERMINAL
            exec_support = tuple(ev.evidence_id for _, ev in succeeded)
            exec_contra = ()
            exec_reason = f"All {len(succeeded)} tracked command(s) succeeded in verified receipts."

    obligations.append(
        ObligationVerdict(
            obligation_id="ob.completion.observed-execution",
            description="Completion claims must be backed by passing, tamper-evident execution receipts.",
            state=exec_state,
            finality=exec_finality,
            required_min_tier=EvidenceTier.OBSERVED_TOOL,
            blocking=True,
            supporting_evidence_ids=exec_support,
            contradicting_evidence_ids=exec_contra,
            reason=exec_reason,
            rule_id="completion.execution.failed_receipt",
        )
    )

    # 2. Evidence freshness against expected git commit / dirty working tree
    if verified_entries and (
        expected_git_head_sha is not None
        or any(rec.get("git_dirty") is True for _, rec, _ in verified_entries)
    ):
        stale = []
        dirty = []
        if expected_git_head_sha is not None:
            target_sha = expected_git_head_sha.strip().lower()
            stale = [
                (rec, ev)
                for _, rec, ev in verified_entries
                if rec.get("git_head_sha") != target_sha
            ]
        dirty = [(rec, ev) for _, rec, ev in verified_entries if rec.get("git_dirty") is True]

        if stale:
            fresh_state = ObligationState.REFUTED
            fresh_finality = Finality.TERMINAL
            fresh_support: tuple[str, ...] = ()
            fresh_contra = tuple(ev.evidence_id for _, ev in stale)
            fresh_reason = f"{len(stale)} receipt(s) do not match expected git commit {expected_git_head_sha}."
            findings.append(
                AuditFinding(
                    finding_id="finding.completion.stale-commit",
                    rule_id="completion.receipt.stale_commit",
                    severity=Severity.BLOCKER,
                    category="freshness",
                    message=fresh_reason,
                    suggested_fix="Re-run verification commands against the target commit and supply fresh receipts.",
                    evidence_ids=fresh_contra,
                    needs_human_decision=True,
                )
            )
        elif dirty:
            fresh_state = ObligationState.UNPROVED
            fresh_finality = Finality.PROVISIONAL
            fresh_support = ()
            fresh_contra = ()
            fresh_reason = f"{len(dirty)} receipt(s) were captured on a dirty git working tree."
            findings.append(
                AuditFinding(
                    finding_id="finding.completion.dirty-worktree",
                    rule_id="completion.receipt.dirty_worktree",
                    severity=Severity.MAJOR,
                    category="freshness",
                    message=fresh_reason,
                    suggested_fix="Commit or stash changes and re-capture verification receipts if reproducibility is required.",
                    evidence_ids=tuple(ev.evidence_id for _, ev in dirty),
                )
            )
            unknowns.append(
                UnknownItem(
                    unknown_id="unknown.completion.dirty-worktree",
                    question="Were uncommitted edits included or omitted during receipt capture?",
                    reason="git_dirty=true",
                    blocking=True,
                    owner="human",
                    related_obligation_ids=("ob.completion.evidence-freshness",),
                )
            )
        else:
            fresh_state = ObligationState.SATISFIED
            fresh_finality = Finality.TERMINAL
            fresh_support = tuple(ev.evidence_id for _, _, ev in verified_entries)
            fresh_contra = ()
            fresh_reason = "All receipts match the expected clean git commit."

        obligations.append(
            ObligationVerdict(
                obligation_id="ob.completion.evidence-freshness",
                description="Execution receipts must match the audited git commit on a clean tree.",
                state=fresh_state,
                finality=fresh_finality,
                required_min_tier=EvidenceTier.OBSERVED_TOOL,
                blocking=True,
                supporting_evidence_ids=fresh_support,
                contradicting_evidence_ids=fresh_contra,
                reason=fresh_reason,
                rule_id="completion.receipt.stale_commit",
            )
        )

    # 3. Existing workflow finish_check prose/hygiene rules (self_report tier only)
    raw_finish = apply_severity_profile(
        finish_check(summary=summary, evidence=evidence_text, context=context, strict=strict),
        profile,
    )
    wf_findings, wf_unknowns, wf_decisions = extract_workflow_items(
        raw_finish,
        source_text=combined,
        evidence_id=self_ev_id,
        id_prefix="completion",
    )
    wf_ob, _ = derive_workflow_obligation(
        raw_finish,
        obligation_id="ob.completion.report-hygiene",
        description="Completion report must state residual risks, checks not run, and security/behavior notes.",
        evidence_id=self_ev_id,
        required_min_tier=EvidenceTier.SELF_REPORT,
    )
    obligations.append(wf_ob)
    findings.extend(wf_findings)
    unknowns.extend(wf_unknowns)
    human_decisions.extend(wf_decisions)

    if any(
        ob.blocking
        and ob.state in {ObligationState.REFUTED, ObligationState.CONFLICT, ObligationState.INVALID}
        for ob in obligations
    ):
        disposition = Disposition.BLOCK
    elif any(ob.blocking and ob.state == ObligationState.UNPROVED for ob in obligations):
        disposition = Disposition.WARN
    else:
        disposition = Disposition.PASS

    subject = SubjectRef(
        subject_id=f"completion.{digest[:24]}",
        subject_kind="completion-claim",
        digest=ContentDigest(value=digest),
        label="completion claim + receipts",
        git_commit_sha=(
            expected_git_head_sha.strip().lower()
            if expected_git_head_sha and len(expected_git_head_sha.strip()) == 40
            else None
        ),
    )
    return build_audit_envelope(
        audit_kind="completion",
        subject=subject,
        obligations=obligations,
        evidence=evidence,
        findings=findings,
        unknowns=unknowns,
        human_decisions_required=human_decisions,
        disposition=disposition,
        limitations=(
            "Execution receipts bind local command outputs and SHA-256 digests, not external cryptographic attestation.",
            "Self-reported prose never satisfies observed_tool obligations.",
            "Workflow disposition 'pass' is not human acceptance.",
        ),
        recorded_at=recorded_at,
    )


__all__ = ["audit_completion_v2"]
