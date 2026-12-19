"""Unified v2 implementation plan audit."""

from __future__ import annotations

from typing import Any

from semantic_guard_workflow.plan_audit import audit_plan
from semantic_guard_workflow.severity_profiles import apply_severity_profile

from ._projection import project_workflow_result_to_v2


def audit_plan_v2(
    plan: str,
    *,
    request: str = "",
    context: str = "",
    strict: bool = True,
    profile: str = "default",
    recorded_at: str | None = None,
) -> dict[str, Any]:
    """Audit an implementation plan and return a sealed ``semantic-guard-audit/v2`` envelope."""
    raw = apply_severity_profile(
        audit_plan(plan=plan, request=request, context=context, strict=strict, input_kind="plan"),
        profile,
    )
    return project_workflow_result_to_v2(
        raw,
        audit_kind="plan",
        subject_kind="plan",
        source_text=plan,
        id_prefix="plan",
        description="Implementation plan must cover scope, non-goals, risk/rollback, verification, and completion evidence.",
        recorded_at=recorded_at,
    )


__all__ = ["audit_plan_v2"]
