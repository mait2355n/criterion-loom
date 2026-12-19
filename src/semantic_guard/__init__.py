"""Criterion Loom (semantic-guard) v2 unified audit engine (lazy-loaded exports)."""

from __future__ import annotations

from importlib import import_module
from typing import Any

from ._version import __version__

_LAZY_EXPORTS: dict[str, tuple[str, str]] = {
    "EpistemicInvariantError": ("semantic_guard.core", "EpistemicInvariantError"),
    "EvidenceTier": ("semantic_guard.core", "EvidenceTier"),
    "ReceiptValidationError": ("semantic_guard.evidence", "ReceiptValidationError"),
    "SPEC_MODES": ("semantic_guard.audit.spec", "SPEC_MODES"),
    "StrictSchemaError": ("semantic_guard.core", "StrictSchemaError"),
    "audit_change_v2": ("semantic_guard.audit.change", "audit_change_v2"),
    "audit_claim_scope_v2": ("semantic_guard.audit.formal_claims", "audit_claim_scope_v2"),
    "audit_completion_v2": ("semantic_guard.audit.completion", "audit_completion_v2"),
    "audit_direction_binding_v2": ("semantic_guard.audit.direction", "audit_direction_binding_v2"),
    "audit_invalidation_v2": ("semantic_guard.audit.formal_claims", "audit_invalidation_v2"),
    "audit_lifecycle_trace_v2": ("semantic_guard.audit.repair_trace", "audit_lifecycle_trace_v2"),
    "audit_plan_v2": ("semantic_guard.audit.plan", "audit_plan_v2"),
    "audit_production_v2": ("semantic_guard.audit.formal_claims", "audit_production_v2"),
    "audit_repair_cycle_v2": ("semantic_guard.audit.repair_trace", "audit_repair_cycle_v2"),
    "audit_requirement_v2": ("semantic_guard.audit.requirement", "audit_requirement_v2"),
    "audit_spec_v2": ("semantic_guard.audit.spec", "audit_spec_v2"),
    "build_acceptance_packet_v2": ("semantic_guard.audit.acceptance", "build_acceptance_packet_v2"),
    "build_audit_envelope": ("semantic_guard.core", "build_audit_envelope"),
    "capture_command_receipt": ("semantic_guard.evidence", "capture_command_receipt"),
    "collect_git_diff": ("semantic_guard.evidence", "collect_git_diff"),
    "load_v2_schema": ("semantic_guard.core", "load_v2_schema"),
    "parse_unified_diff": ("semantic_guard.evidence", "parse_unified_diff"),
    "run_independent_review": ("semantic_guard.review", "run_independent_review"),
    "run_quality_checks": ("semantic_guard.quality", "run_quality_checks"),
    "validate_acceptance_packet_v2": ("semantic_guard.audit.acceptance", "validate_acceptance_packet_v2"),
    "validate_audit_envelope": ("semantic_guard.core", "validate_audit_envelope"),
    "verify_execution_receipt": ("semantic_guard.evidence", "verify_execution_receipt"),
}

__all__ = ["__version__", *sorted(_LAZY_EXPORTS)]


def __getattr__(name: str) -> Any:
    target = _LAZY_EXPORTS.get(name)
    if target is None:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    module_name, attr_name = target
    value = getattr(import_module(module_name), attr_name)
    globals()[name] = value
    return value


def __dir__() -> list[str]:
    return sorted(set(globals()) | set(__all__))
