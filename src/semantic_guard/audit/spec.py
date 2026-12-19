"""Unified v2 specification, exploration, requirement, convention, and membership audit."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from semantic_guard.providers import AnalysisProvider
from semantic_guard_workflow.artifact_membership import audit_artifact_membership
from semantic_guard_workflow.conventions import audit_conventions
from semantic_guard_workflow.decision_state import audit_decision_state
from semantic_guard_workflow.exploration import explore_request
from semantic_guard_workflow.request_audit import audit_request
from semantic_guard_workflow.severity_profiles import apply_severity_profile
from semantic_guard_workflow.target_understanding import understand_target

from ._projection import project_workflow_result_to_v2
from .direction import audit_direction_binding_v2
from .requirement import audit_requirement_v2

SPEC_MODES = frozenset(
    {
        "explore",
        "understand",
        "requirement",
        "document",
        "decision_state",
        "conventions",
        "artifact_membership",
        "requirement_relations",
        "direction_binding",
    }
)


def audit_spec_v2(
    text: str,
    *,
    mode: str = "requirement",
    context: str = "",
    strict: bool = True,
    profile: str = "default",
    morphology_provider: AnalysisProvider | None = None,
    dependency_provider: AnalysisProvider | None = None,
    llm_candidate_bundle: Mapping[str, Any] | None = None,
    artifact_options: Mapping[str, Any] | None = None,
    recorded_at: str | None = None,
) -> dict[str, Any]:
    """Dispatch specification-phase audits into one ``semantic-guard-audit/v2`` contract."""
    if mode not in SPEC_MODES:
        raise ValueError(f"Unsupported spec audit mode {mode!r}; expected one of {sorted(SPEC_MODES)}")

    if mode == "requirement_relations":
        return audit_requirement_v2(
            text,
            morphology_provider=morphology_provider,
            dependency_provider=dependency_provider,
            llm_candidate_bundle=llm_candidate_bundle,
            recorded_at=recorded_at,
        )
    if mode == "direction_binding":
        return audit_direction_binding_v2(
            text,
            context=context,
            morphology_provider=morphology_provider,
            recorded_at=recorded_at,
        )

    if mode == "explore":
        raw = apply_severity_profile(explore_request(text=text, context=context, strict=strict), profile)
        return project_workflow_result_to_v2(
            raw,
            audit_kind="spec-explore",
            subject_kind="exploration",
            source_text=text,
            id_prefix="explore",
            description="Pre-specification ambiguities and required questions must be surfaced.",
            recorded_at=recorded_at,
        )
    if mode == "understand":
        raw = apply_severity_profile(understand_target(text=text, context=context, strict=strict), profile)
        return project_workflow_result_to_v2(
            raw,
            audit_kind="spec-understand",
            subject_kind="target-understanding",
            source_text=text,
            id_prefix="understand",
            description="Target, purpose, value, non-goals, unknowns, and validation route must be explicit.",
            recorded_at=recorded_at,
        )
    if mode == "requirement":
        raw = apply_severity_profile(
            audit_request(text=text, context=context, strict=strict, input_kind="requirement"),
            profile,
        )
        return project_workflow_result_to_v2(
            raw,
            audit_kind="spec-requirement",
            subject_kind="requirement",
            source_text=text,
            id_prefix="requirement",
            description="Requirement specification rules must be satisfied without unstated gaps.",
            recorded_at=recorded_at,
        )
    if mode == "document":
        raw = apply_severity_profile(
            audit_request(text=text, context=context, strict=strict, input_kind="document"),
            profile,
        )
        return project_workflow_result_to_v2(
            raw,
            audit_kind="spec-document",
            subject_kind="document",
            source_text=text,
            id_prefix="document",
            description="Document quality and overclaim-prevention rules must be satisfied.",
            recorded_at=recorded_at,
        )
    if mode == "decision_state":
        raw = apply_severity_profile(
            audit_decision_state(text=text, context=context, strict=strict, input_kind="document"),
            profile,
        )
        return project_workflow_result_to_v2(
            raw,
            audit_kind="spec-decision-state",
            subject_kind="decision-state",
            source_text=text,
            id_prefix="decision-state",
            description="Decided, undecided, hypothetical, inferred, and evidence-gap states must stay separated.",
            recorded_at=recorded_at,
        )
    if mode == "conventions":
        raw = apply_severity_profile(
            audit_conventions(text=text, context=context, strict=strict, input_kind="document"),
            profile,
        )
        return project_workflow_result_to_v2(
            raw,
            audit_kind="spec-conventions",
            subject_kind="conventions",
            source_text=text,
            id_prefix="conventions",
            description="Public I/O, CLI, MCP, error, and record conventions must be covered.",
            recorded_at=recorded_at,
        )

    # mode == "artifact_membership"
    opts = dict(artifact_options or {})
    raw = apply_severity_profile(
        audit_artifact_membership(text, strict=strict, **opts),
        profile,
    )
    return project_workflow_result_to_v2(
        raw,
        audit_kind="spec-artifact-membership",
        subject_kind="artifact",
        source_text=text,
        id_prefix="membership",
        description="Artifact contents must respect declared purpose, audience, and inclusion/exclusion boundaries.",
        recorded_at=recorded_at,
    )


__all__ = ["SPEC_MODES", "audit_spec_v2"]
