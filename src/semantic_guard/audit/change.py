"""Evidence-backed change audit combining real git diffs, scope checks, and diff rules."""

from __future__ import annotations

import hashlib
from collections.abc import Sequence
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
    HumanDecisionItem,
    ObligationState,
    ObligationVerdict,
    Severity,
    SubjectRef,
    UnknownItem,
)
from semantic_guard.evidence import (
    check_scope_compliance,
    collect_git_diff,
    parse_unified_diff,
)
from semantic_guard_workflow.diff_audit import audit_diff
from semantic_guard_workflow.severity_profiles import apply_severity_profile

from ._projection import (
    derive_workflow_obligation,
    extract_workflow_items,
    safe_stable_id,
)


def audit_change_v2(
    *,
    diff: str = "",
    repo_root: Path | str | None = None,
    base_ref: str | None = None,
    staged: bool = False,
    intent: str = "",
    declared_scope: Sequence[str] = (),
    context: str = "",
    strict: bool = True,
    profile: str = "default",
    recorded_at: str | None = None,
) -> dict[str, Any]:
    """Audit a code change using either a live ``git diff`` or a supplied unified diff."""
    evidence: list[EvidenceItem] = []
    findings: list[AuditFinding] = []
    unknowns: list[UnknownItem] = []
    human_decisions: list[HumanDecisionItem] = []
    obligations: list[ObligationVerdict] = []

    git_commit_sha: str | None = None
    if repo_root is not None:
        parsed, git_ev = collect_git_diff(repo_root, base_ref=base_ref, staged=staged)
        diff_text = parsed.raw_text
        diff_tier = EvidenceTier.OBSERVED_GIT
        diff_ev_id = git_ev.evidence_id
        git_commit_sha = git_ev.metadata.get("git_head_sha")
        evidence.append(git_ev)
    else:
        parsed = parse_unified_diff(diff)
        diff_text = diff
        diff_tier = EvidenceTier.STRUCTURED_DOC
        diff_ev_id = "ev.input.diff"
        evidence.append(
            EvidenceItem(
                evidence_id=diff_ev_id,
                tier=diff_tier,
                summary=f"Caller-supplied diff text ({len(parsed.files)} file(s))",
                source_ref="input:diff",
                digest=ContentDigest(value=parsed.raw_sha256),
                metadata={
                    "file_count": len(parsed.files),
                    "changed_paths": list(parsed.changed_paths),
                    "test_weakening_count": len(parsed.test_weakening_signals),
                },
            )
        )

    # 1. Test preservation obligation (blocks test deletion, skip injection, assertion stripping)
    if parsed.test_weakening_signals:
        test_state = ObligationState.REFUTED
        test_finality = Finality.TERMINAL
        test_reason = f"{len(parsed.test_weakening_signals)} test-weakening signal(s) detected"
        for idx, sig in enumerate(parsed.test_weakening_signals):
            findings.append(
                AuditFinding(
                    finding_id=safe_stable_id(f"finding.change.test.{idx}.{sig.kind}", "finding"),
                    rule_id="change.test_preservation.weakened",
                    severity=Severity.BLOCKER if strict else Severity.MAJOR,
                    category="test-preservation",
                    message=f"[{sig.kind}] {sig.path}: {sig.detail}",
                    suggested_fix="Restore removed/disabled tests or record explicit human-approved rationale.",
                    evidence_ids=(diff_ev_id,),
                    needs_human_decision=True,
                )
            )
        human_decisions.append(
            HumanDecisionItem(
                decision_id="decision.change.test-weakening",
                prompt="Confirm whether the detected test deletion or weakening is intentional.",
                options=("restore_tests", "approve_removal_with_rationale", "defer"),
                reason=test_reason,
                blocking=True,
            )
        )
    elif parsed.files:
        test_state = ObligationState.SATISFIED
        test_finality = Finality.TERMINAL
        test_reason = "No test-weakening signals detected in parsed diff."
    else:
        test_state = ObligationState.NOT_APPLICABLE
        test_finality = Finality.TERMINAL
        test_reason = "No file changes present in diff."

    obligations.append(
        ObligationVerdict(
            obligation_id="ob.change.test-preservation",
            description="Existing tests must not be silently deleted, skipped, or stripped of assertions.",
            state=test_state,
            finality=test_finality,
            required_min_tier=diff_tier,
            blocking=True,
            supporting_evidence_ids=(diff_ev_id,) if test_state == ObligationState.SATISFIED else (),
            contradicting_evidence_ids=(diff_ev_id,) if test_state == ObligationState.REFUTED else (),
            reason=test_reason,
            rule_id="change.test_preservation.weakened",
        )
    )

    # 2. Declared scope compliance obligation
    scope_patterns = tuple(item.strip() for item in declared_scope if str(item).strip())
    if scope_patterns:
        scope_report = check_scope_compliance(parsed, scope_patterns)
        if scope_report.out_of_scope_files:
            scope_state = ObligationState.REFUTED
            scope_reason = f"Out-of-scope files modified: {list(scope_report.out_of_scope_files)}"
            findings.append(
                AuditFinding(
                    finding_id="finding.change.scope.out-of-bounds",
                    rule_id="change.scope.out_of_bounds",
                    severity=Severity.BLOCKER if strict else Severity.MAJOR,
                    category="scope",
                    message=scope_reason,
                    suggested_fix="Revert out-of-scope edits or update the declared plan scope explicitly.",
                    evidence_ids=(diff_ev_id,),
                    needs_human_decision=True,
                )
            )
            human_decisions.append(
                HumanDecisionItem(
                    decision_id="decision.change.scope-expansion",
                    prompt="Approve the expanded change scope or revert out-of-scope files.",
                    options=("revert_out_of_scope", "expand_scope", "defer"),
                    reason=scope_reason,
                    blocking=True,
                )
            )
        else:
            scope_state = ObligationState.SATISFIED
            scope_reason = f"All {len(scope_report.in_scope_files)} changed file(s) stayed within declared scope."

        obligations.append(
            ObligationVerdict(
                obligation_id="ob.change.scope-compliance",
                description="Modified files must remain within the declared plan scope.",
                state=scope_state,
                finality=Finality.TERMINAL,
                required_min_tier=diff_tier,
                blocking=True,
                supporting_evidence_ids=(diff_ev_id,) if scope_state == ObligationState.SATISFIED else (),
                contradicting_evidence_ids=(diff_ev_id,) if scope_state == ObligationState.REFUTED else (),
                reason=scope_reason,
                rule_id="change.scope.out_of_bounds",
            )
        )

    # 3. Existing workflow diff audit rules
    raw_diff_audit = apply_severity_profile(
        audit_diff(
            diff=diff_text,
            intent=intent,
            context=context,
            strict=strict,
            input_kind="diff-summary",
        ),
        profile,
    )
    wf_findings, wf_unknowns, wf_decisions = extract_workflow_items(
        raw_diff_audit,
        source_text=diff_text,
        evidence_id=diff_ev_id,
        id_prefix="change",
    )
    wf_ob, _ = derive_workflow_obligation(
        raw_diff_audit,
        obligation_id="ob.change.workflow-rules",
        description="Traceability, security, test-obligation, and contract rules must pass.",
        evidence_id=diff_ev_id,
        required_min_tier=diff_tier,
    )
    obligations.append(wf_ob)
    findings.extend(wf_findings)
    unknowns.extend(wf_unknowns)
    human_decisions.extend(wf_decisions)

    # Conservative overall disposition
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

    digest_hex = parsed.raw_sha256 or hashlib.sha256(diff_text.encode("utf-8")).hexdigest()
    subject = SubjectRef(
        subject_id=f"change.{digest_hex[:24]}",
        subject_kind="diff",
        digest=ContentDigest(value=digest_hex),
        label=f"git diff ({len(parsed.files)} file(s))" if repo_root is not None else "supplied diff",
        git_commit_sha=git_commit_sha,
    )
    return build_audit_envelope(
        audit_kind="change",
        subject=subject,
        obligations=obligations,
        evidence=evidence,
        findings=findings,
        unknowns=unknowns,
        human_decisions_required=human_decisions,
        disposition=disposition,
        limitations=(
            "Live git diff evidence reflects the local working tree/ref only; unpushed or untracked files may differ."
            if repo_root is not None
            else "Caller-supplied diff text is structured_doc evidence, not directly observed from git.",
            "Static test-weakening heuristics catch common deletions/skips but cannot prove semantic test adequacy.",
        ),
        recorded_at=recorded_at,
    )


__all__ = ["audit_change_v2"]
