"""Single unified MCP server for Criterion Loom (semantic-guard) v2 — exactly 8 tools."""

from __future__ import annotations

import os
from typing import Any

from mcp.server.fastmcp import FastMCP
from pydantic import StrictBool

from semantic_guard.audit import (
    AcceptancePacketError,
    audit_change_v2,
    audit_claim_scope_v2,
    audit_completion_v2,
    audit_invalidation_v2,
    audit_lifecycle_trace_v2,
    audit_plan_v2,
    audit_production_v2,
    audit_repair_cycle_v2,
    audit_spec_v2,
    build_acceptance_packet_v2,
    validate_acceptance_packet_v2,
)
from semantic_guard.core import load_v2_schema
from semantic_guard.nlp import build_dependency_provider, build_morphology_provider
from semantic_guard.review import (
    DEFAULT_CODEX_MODEL,
    DEFAULT_TIMEOUT_SECONDS,
    ReviewJobStore,
    run_independent_review,
)
from semantic_guard_workflow.runtime.backends import resolve_mcp_working_directory

EXPECTED_TOOL_NAMES: frozenset[str] = frozenset(
    {
        "audit_spec",
        "audit_plan",
        "audit_change",
        "audit_completion",
        "audit_claims",
        "audit_repair_and_trace",
        "independent_review",
        "acceptance_packet",
    }
)

mcp = FastMCP("semantic-guard", json_response=True)
_review_jobs = ReviewJobStore()


@mcp.tool()
def audit_spec(
    text: str,
    mode: str = "requirement",
    context: str = "",
    strict: bool = True,
    profile: str = "default",
    morphology: str = "none",
    dependency: str = "none",
    llm_candidate_bundle: dict[str, Any] | None = None,
    artifact_options: dict[str, Any] | None = None,
    recorded_at: str | None = None,
) -> dict[str, Any]:
    """Audit specs, exploration questions, requirements, direction binding, decision states, conventions, or artifact membership."""
    morph = build_morphology_provider(morphology)
    dep = build_dependency_provider(dependency)
    return audit_spec_v2(
        text,
        mode=mode,
        context=context,
        strict=strict,
        profile=profile,
        morphology_provider=morph,
        dependency_provider=dep,
        llm_candidate_bundle=llm_candidate_bundle,
        artifact_options=artifact_options,
        recorded_at=recorded_at,
    )


@mcp.tool()
def audit_plan(
    plan: str,
    request: str = "",
    context: str = "",
    strict: bool = True,
    profile: str = "default",
    recorded_at: str | None = None,
) -> dict[str, Any]:
    """Audit an implementation plan for scope, non-goals, risk/rollback, verification, and completion evidence."""
    return audit_plan_v2(
        plan,
        request=request,
        context=context,
        strict=strict,
        profile=profile,
        recorded_at=recorded_at,
    )


@mcp.tool()
def audit_change(
    diff: str = "",
    repo_root: str = "",
    base_ref: str = "",
    staged: bool = False,
    intent: str = "",
    declared_scope: list[str] | None = None,
    context: str = "",
    strict: bool = True,
    profile: str = "default",
    recorded_at: str | None = None,
) -> dict[str, Any]:
    """Audit a live git diff (bounded to server cwd / SEMANTIC_GUARD_WORKDIR_ROOTS) or a supplied diff for test weakening, scope compliance, and diff rules."""
    resolved_repo: str | None = None
    if repo_root.strip():
        resolved_repo = resolve_mcp_working_directory(repo_root.strip(), os.environ)
    return audit_change_v2(
        diff=diff,
        repo_root=resolved_repo,
        base_ref=base_ref.strip() or None,
        staged=staged,
        intent=intent,
        declared_scope=tuple(declared_scope or ()),
        context=context,
        strict=strict,
        profile=profile,
        recorded_at=recorded_at,
    )


@mcp.tool()
def audit_completion(
    summary: str,
    evidence_text: str = "",
    receipts: list[dict[str, Any]] | None = None,
    expected_git_head_sha: str = "",
    require_receipt: bool = False,
    context: str = "",
    strict: bool = True,
    profile: str = "default",
    recorded_at: str | None = None,
) -> dict[str, Any]:
    """Audit completion claims against verified execution receipts; self-report never proves execution occurred."""
    return audit_completion_v2(
        summary,
        evidence_text=evidence_text,
        receipts=tuple(receipts or ()),
        expected_git_head_sha=expected_git_head_sha.strip() or None,
        require_receipt=require_receipt,
        context=context,
        strict=strict,
        profile=profile,
        recorded_at=recorded_at,
    )


@mcp.tool()
def audit_claims(
    kind: str,
    payload: dict[str, Any],
    force_source: bool = False,
    use_lean: bool = True,
    recorded_at: str | None = None,
) -> dict[str, Any]:
    """Run claim_scope, production or invalidation. For claim_scope use payload={"text": "提案pを採る。"}
    or supply structured reviews. Japanese source readings are NLP signals, separate from Lean replay.
    """
    if kind == "claim_scope":
        return audit_claim_scope_v2(payload, force_source=force_source, recorded_at=recorded_at)
    if kind == "production":
        return audit_production_v2(payload, force_source=force_source, recorded_at=recorded_at)
    if kind == "invalidation":
        raw_edges = payload.get("edges") or []
        edges = [(str(edge[0]), str(edge[1])) for edge in raw_edges]
        changed = [str(item) for item in (payload.get("changed") or [])]
        return audit_invalidation_v2(
            edges,
            changed,
            use_lean=use_lean,
            force_source=force_source,
            recorded_at=recorded_at,
        )
    raise ValueError(f"Unsupported claims kind {kind!r}; expected claim_scope, production, or invalidation")


@mcp.tool()
def audit_repair_and_trace(
    mode: str,
    before_envelope: dict[str, Any] | None = None,
    after_envelope: dict[str, Any] | None = None,
    repair_note: str = "",
    stages: dict[str, dict[str, Any]] | None = None,
    dependency_edges: list[list[str]] | None = None,
    changed_stages: list[str] | None = None,
    use_lean: bool = True,
    recorded_at: str | None = None,
) -> dict[str, Any]:
    """Compare before/after repair envelopes (mode='repair') or validate lifecycle trace invalidation (mode='trace')."""
    if mode == "repair":
        if before_envelope is None or after_envelope is None:
            raise ValueError("before_envelope and after_envelope are required for mode='repair'")
        return audit_repair_cycle_v2(
            before_envelope,
            after_envelope,
            repair_note=repair_note,
            recorded_at=recorded_at,
        )
    if mode == "trace":
        edges = [(str(edge[0]), str(edge[1])) for edge in (dependency_edges or ())]
        return audit_lifecycle_trace_v2(
            stages or {},
            dependency_edges=edges,
            changed_stages=tuple(changed_stages or ()),
            use_lean=use_lean,
            recorded_at=recorded_at,
        )
    raise ValueError(f"Unsupported mode {mode!r}; expected 'repair' or 'trace'")


@mcp.tool()
def independent_review(
    action: str = "plan",
    payload: dict[str, Any] | None = None,
    job_id: str = "",
    execute: StrictBool = False,
    backend: str = "codex",
    model: str = DEFAULT_CODEX_MODEL,
    timeout_seconds: int = DEFAULT_TIMEOUT_SECONDS,
    working_directory: str = "",
    include_schema: bool = False,
    include_result: bool = True,
    include_prompt: bool = False,
) -> dict[str, Any]:
    """Preview with plan. Starting a background review requires start with execute=true.

    Use status on the same server to retrieve the job. Only codex and claude
    are supported. Review results are advisory.
    """
    return run_independent_review(
        action=action,
        payload=payload,
        job_id=job_id,
        execute=execute,
        backend=backend,
        model=model,
        timeout_seconds=timeout_seconds,
        working_directory=working_directory,
        include_schema=include_schema,
        include_result=include_result,
        include_prompt=include_prompt,
        mcp_mode=True,
        job_store=_review_jobs,
    )


@mcp.tool()
def acceptance_packet(
    action: str = "build",
    payload: dict[str, Any] | None = None,
    strict: bool = True,
    schema_name: str = "",
) -> dict[str, Any]:
    """Build or validate a human acceptance packet, or retrieve a closed v2 JSON schema."""
    if action == "schema":
        return load_v2_schema(schema_name or "audit-envelope")
    if action == "validate":
        try:
            verified = validate_acceptance_packet_v2(payload or {}, strict=strict)
            return {"valid": True, "packet": verified}
        except AcceptancePacketError as exc:
            return {"valid": False, "error": str(exc)}
    if action == "build":
        body = payload or {}
        return build_acceptance_packet_v2(
            original_request=str(body.get("original_request", "")),
            artifact_kind=str(body.get("artifact_kind", "change")),
            artifact_reference=str(body.get("artifact_reference", "")),
            artifact_summary=str(body.get("artifact_summary", "")),
            envelopes=body.get("envelopes") or (),
            receipts=body.get("receipts") or (),
            residual_risks=body.get("residual_risks") or (),
        )
    raise ValueError(f"Unsupported acceptance_packet action {action!r}; expected build, validate, or schema")


def main() -> None:
    mcp.run()


__all__ = ["EXPECTED_TOOL_NAMES", "main", "mcp"]
