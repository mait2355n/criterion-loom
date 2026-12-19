"""Unified v2 audit functions emitting ``semantic-guard-audit/v2`` envelopes (lazy-loaded)."""

from __future__ import annotations

from importlib import import_module
from typing import Any

_LAZY_EXPORTS: dict[str, tuple[str, str]] = {
    "ACCEPTANCE_PACKET_SCHEMA_VERSION": ("semantic_guard.audit.acceptance", "ACCEPTANCE_PACKET_SCHEMA_VERSION"),
    "AcceptancePacketError": ("semantic_guard.audit.acceptance", "AcceptancePacketError"),
    "SPEC_MODES": ("semantic_guard.audit.spec", "SPEC_MODES"),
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
    "validate_acceptance_packet_v2": ("semantic_guard.audit.acceptance", "validate_acceptance_packet_v2"),
}

__all__ = sorted(_LAZY_EXPORTS)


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
