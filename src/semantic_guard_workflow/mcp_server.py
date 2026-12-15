from __future__ import annotations

import os
from typing import Any

from mcp.server.fastmcp import FastMCP

from semantic_guard_workflow.acceptance_review import build_acceptance_review_bundle_template, validate_acceptance_review_bundle
from semantic_guard_workflow.artifact_membership import audit_artifact_membership
from semantic_guard_workflow.runtime.backends import (
    resolve_mcp_working_directory,
    validate_mcp_backend,
    validate_model,
    validate_timeout_seconds,
)
from semantic_guard_workflow.runtime.exploration import (
    DEFAULT_CODEX_MODEL as DEFAULT_EXPLORATION_CODEX_MODEL,
    DEFAULT_TIMEOUT_SECONDS as DEFAULT_EXPLORATION_TIMEOUT_SECONDS,
    CodexExecExplorationRequest,
    run_codex_exec_exploration,
)
from semantic_guard_workflow.runtime.review import DEFAULT_CODEX_MODEL, DEFAULT_TIMEOUT_SECONDS, CodexExecReviewRequest, run_codex_exec_review
from semantic_guard_workflow.conventions import audit_conventions, load_conventions_catalog
from semantic_guard_workflow.core import (
    apply_logical_trace_mode,
    audit_decision_state,
    audit_diff,
    audit_plan,
    audit_request,
    finish_check,
    understand_target,
)
from semantic_guard_workflow.doctor import run_doctor
from semantic_guard_workflow.escalation import review_if_needed
from semantic_guard_workflow.evaluation import DEFAULT_FIXTURE_ROOT, evaluate_fixture_tree
from semantic_guard_workflow.exploration import explore_request
from semantic_guard_workflow.runtime.exploration_jobs import ExplorationJobStore
from semantic_guard_workflow.models import load_audit_result_schema
from semantic_guard_workflow.japanese_morphology import SudachiMorphologyProvider
from semantic_guard_workflow.request_exploration_review import load_request_exploration_review_schema
from semantic_guard_workflow.runtime.review_jobs import ReviewJobStore, start_review_if_needed_job
from semantic_guard_workflow.rule_mapping import rule_detector_mappings, unmapped_rule_ids
from semantic_guard_workflow.rules import RULES
from semantic_guard_workflow.severity_profiles import apply_severity_profile
from semantic_guard_workflow.traceability import build_trace_report

mcp = FastMCP("semantic-guard-workflow", json_response=True)
_review_jobs = ReviewJobStore()
_exploration_jobs = ExplorationJobStore()


def _mcp_backend(backend: str) -> str:
    """Return ``backend`` when MCP may select it, else raise ``ValueError``.

    The ``command`` backend runs an operator-supplied template and stays CLI-only.
    """
    validate_mcp_backend(backend)
    return backend


def _reviewer_options(model: str, timeout_seconds: int, working_directory: str, backend: str) -> dict[str, Any]:
    """Validated reviewer options of one MCP call; raise ``ValueError`` (reported as ``input_error``) before anything starts.

    ``working_directory`` must be an existing directory under the server's current
    directory or ``SEMANTIC_GUARD_WORKDIR_ROOTS``; it is returned as its real path.
    """
    validate_timeout_seconds(timeout_seconds)
    validate_model(model)
    return {
        "model": model,
        "timeout_seconds": timeout_seconds,
        "working_directory": resolve_mcp_working_directory(working_directory, os.environ),
        "backend": _mcp_backend(backend),
    }


@mcp.tool()
def explore_request_tool(text: str, context: str = "", strict: bool = True, profile: str = "default") -> dict[str, object]:
    """Expose material ambiguities and necessary questions before turning an open-ended idea into a spec."""
    return apply_severity_profile(explore_request(text=text, context=context, strict=strict), profile)


@mcp.tool()
def llm_explore_request_tool(
    text: str,
    context: str = "",
    execute: bool = False,
    model: str = DEFAULT_EXPLORATION_CODEX_MODEL,
    timeout_seconds: int = DEFAULT_EXPLORATION_TIMEOUT_SECONDS,
    working_directory: str = "",
    include_schema: bool = False,
    backend: str = "codex",
) -> dict[str, object]:
    """Run or dry-run an isolated LLM exploration reviewer for pre-spec questions. Dry-run is the default."""
    deterministic_exploration = explore_request(text=text, context=context, strict=True)
    try:
        request = CodexExecExplorationRequest.from_mapping(
            {
                "text": text,
                "context": context,
                "deterministic_exploration": deterministic_exploration,
            },
            codex_binary="codex",
            include_schema_in_prompt=include_schema,
            **_reviewer_options(model, timeout_seconds, working_directory, backend),
        )
    except ValueError as exc:
        return {"executed": False, "execution_status": "input_error", "valid": False, "errors": [str(exc)]}
    return run_codex_exec_exploration(request, execute=execute).as_dict()


@mcp.tool()
def llm_explore_request_start_tool(
    text: str,
    context: str = "",
    model: str = DEFAULT_EXPLORATION_CODEX_MODEL,
    timeout_seconds: int = DEFAULT_EXPLORATION_TIMEOUT_SECONDS,
    working_directory: str = "",
    include_schema: bool = False,
    backend: str = "codex",
) -> dict[str, object]:
    """Start the isolated LLM exploration reviewer as a pollable background job."""
    deterministic_exploration = explore_request(text=text, context=context, strict=True)
    try:
        request = CodexExecExplorationRequest.from_mapping(
            {
                "text": text,
                "context": context,
                "deterministic_exploration": deterministic_exploration,
            },
            codex_binary="codex",
            include_schema_in_prompt=include_schema,
            **_reviewer_options(model, timeout_seconds, working_directory, backend),
        )
    except ValueError as exc:
        return {
            "job_id": None,
            "state": "input_error",
            "done": True,
            "running": False,
            "process_finished": False,
            "exploration_received": False,
            "response_state": "input_error",
            "valid": False,
            "errors": [str(exc)],
        }
    return _exploration_jobs.start(request, metadata={"kind": "llm_explore_request"})


@mcp.tool()
def llm_exploration_status_tool(job_id: str, include_result: bool = True, include_prompt: bool = False) -> dict[str, object]:
    """Return a background LLM exploration job state: running, completed, failed, timed_out, or not_found."""
    return _exploration_jobs.get(job_id, include_result=include_result, include_prompt=include_prompt)


@mcp.tool()
def understand_target_tool(text: str, context: str = "", strict: bool = True, profile: str = "default") -> dict[str, object]:
    """Audit whether the target, purpose, value, non-goals, unknowns, and validation route are understood."""
    return apply_severity_profile(understand_target(text=text, context=context, strict=strict), profile)


@mcp.tool()
def audit_request_tool(
    text: str,
    context: str = "",
    strict: bool = True,
    kind: str = "requirement",
    profile: str = "default",
    logical_trace: str = "summary",
    morphology: str = "none",
) -> dict[str, object]:
    """Audit requirements or documents with kind-aware checks."""
    if morphology not in {"none", "sudachi"}:
        raise ValueError("morphology must be none or sudachi")
    if morphology != "none" and kind != "requirement":
        raise ValueError("morphology is supported only for requirement input")
    morphology_provider = SudachiMorphologyProvider() if morphology == "sudachi" else None
    result = apply_severity_profile(
        audit_request(
            text=text,
            context=context,
            strict=strict,
            input_kind=kind,
            morphology_provider=morphology_provider,
        ),
        profile,
    )
    return apply_logical_trace_mode(result, logical_trace)


@mcp.tool()
def audit_decision_state_tool(
    text: str,
    context: str = "",
    strict: bool = True,
    kind: str = "document",
    profile: str = "default",
) -> dict[str, object]:
    """Expose decided, undecided, hypothetical, inferred, value-judgment, and evidence-gap states without resolving them."""
    return apply_severity_profile(audit_decision_state(text=text, context=context, strict=strict, input_kind=kind), profile)


@mcp.tool()
def audit_artifact_membership_tool(
    text: str,
    artifact_id: str = "",
    artifact_kind: str = "document",
    purpose: str = "",
    audience: str = "",
    intended_use: str = "",
    required_elements: list[str] | None = None,
    prohibited_elements: list[str] | None = None,
    publishable_context: list[str] | None = None,
    evaluation_context: list[str] | None = None,
    audit_only_context: list[str] | None = None,
    non_exportable_context: list[str] | None = None,
    strict: bool = True,
    profile: str = "default",
    production: dict[str, Any] | None = None,
) -> dict[str, object]:
    """Audit membership. Optionally bind production-check/v1 evidence to this exact artifact_id and body."""

    result = audit_artifact_membership(
        text,
        artifact_id=artifact_id,
        artifact_kind=artifact_kind,
        purpose=purpose,
        audience=audience,
        intended_use=intended_use,
        required_elements=required_elements,
        prohibited_elements=prohibited_elements,
        publishable_context=publishable_context,
        evaluation_context=evaluation_context,
        audit_only_context=audit_only_context,
        non_exportable_context=non_exportable_context,
        production=production,
        strict=strict,
    )
    return apply_severity_profile(result, profile)


@mcp.tool()
def audit_plan_tool(
    plan: str,
    request: str = "",
    context: str = "",
    strict: bool = True,
    kind: str = "plan",
    profile: str = "default",
) -> dict[str, object]:
    """Audit an implementation plan for scope, decomposition, risk, verification, validation, and completion evidence."""
    return apply_severity_profile(audit_plan(plan=plan, request=request, context=context, strict=strict, input_kind=kind), profile)


@mcp.tool()
def audit_diff_tool(
    diff: str,
    intent: str = "",
    context: str = "",
    strict: bool = True,
    kind: str = "diff-summary",
    profile: str = "default",
) -> dict[str, object]:
    """Audit a diff or change summary for traceability, meaning preservation, quality, security, tests, and docs."""
    return apply_severity_profile(audit_diff(diff=diff, intent=intent, context=context, strict=strict, input_kind=kind), profile)


@mcp.tool()
def finish_check_tool(
    summary: str,
    evidence: str = "",
    context: str = "",
    strict: bool = True,
    profile: str = "default",
) -> dict[str, object]:
    """Audit completion evidence, acceptance evidence, residual risk, and release blockers."""
    return apply_severity_profile(finish_check(summary=summary, evidence=evidence, context=context, strict=strict), profile)


@mcp.tool()
def audit_conventions_tool(
    text: str,
    context: str = "",
    strict: bool = True,
    kind: str = "document",
    profile: str = "default",
) -> dict[str, object]:
    """Audit public I/O, CLI, MCP, error, record, and repository-profile convention coverage."""
    return apply_severity_profile(audit_conventions(text=text, context=context, strict=strict, input_kind=kind), profile)


@mcp.tool()
def conventions_catalog_tool() -> dict[str, object]:
    """Return the machine-readable baseline convention catalog."""
    return load_conventions_catalog()


@mcp.tool()
def evaluate_fixtures_tool(path: str = str(DEFAULT_FIXTURE_ROOT), include_passed: bool = False) -> dict[str, object]:
    """Evaluate local calibration fixtures and return structured pass/fail data."""
    return evaluate_fixture_tree(path, include_passed=include_passed)


@mcp.tool()
def audit_production_tool(payload: dict[str, Any]) -> dict[str, object]:
    """Check one production-check/v1 decision, revision, reuse or handoff, never ordinary chat.

    Supply context=production, phase=draft/change/decide/reuse/handoff, artifact, revision and
    changed text or structured evidence. Compare origins, observed uses and Lean conditions.
    Returns a pending review and a separate handoff. No truth, approval or ledger writes.
    """
    from semantic_guard_workflow.production import audit_production

    return audit_production(payload)


@mcp.tool()
def audit_claim_scope_tool(payload: dict[str, Any]) -> dict[str, object]:
    """Review one claim-scope/v1 document or {"text": "..."} for Japanese reading candidates.

    Distinguishes withdrawals, corrections, uncertain targets and dependent claims.
    No decisions, external actions, or ledger writes. Readings do not assert a world state.
    """
    from semantic_guard_workflow.claim_scope import audit_claim_scope

    return audit_claim_scope(payload)


@mcp.tool()
def trace_report_tool(payload: dict[str, Any]) -> dict[str, object]:
    """Build a request-plan-diff-finish trace report from a JSON payload."""
    return build_trace_report(payload)


@mcp.tool()
def audit_result_schema_tool() -> dict[str, object]:
    """Return the shared AuditResult JSON schema."""
    return load_audit_result_schema()


@mcp.tool()
def request_exploration_review_schema_tool() -> dict[str, object]:
    """Return the LLM request-exploration review output schema."""
    return load_request_exploration_review_schema()


@mcp.tool()
def rule_detector_map_tool() -> dict[str, object]:
    """Return rule ids mapped to detector and predicate surfaces."""
    mappings = rule_detector_mappings()
    return {
        "rule_count": len(RULES),
        "mapping_count": len(mappings),
        "unmapped_rule_ids": unmapped_rule_ids(),
        "mappings": mappings,
    }


@mcp.tool()
def doctor_tool(project_root: str = ".", run_fixtures: bool = True) -> dict[str, object]:
    """Check local semantic-guard environment, schemas, mappings, CI, and fixtures."""
    return run_doctor(project_root, run_fixtures=run_fixtures)


@mcp.tool()
def llm_review_command_tool(
    payload: dict[str, Any],
    model: str = DEFAULT_CODEX_MODEL,
    timeout_seconds: int = DEFAULT_TIMEOUT_SECONDS,
    working_directory: str = "",
    include_schema: bool = False,
    backend: str = "codex",
) -> dict[str, object]:
    """Build the isolated LLM reviewer command and prompt without executing it. `backend` is `codex` or `claude`."""
    try:
        request = CodexExecReviewRequest.from_mapping(
            payload,
            codex_binary="codex",
            include_schema_in_prompt=include_schema,
            **_reviewer_options(model, timeout_seconds, working_directory, backend),
        )
    except ValueError as exc:
        return {"executed": False, "execution_status": "input_error", "valid": False, "errors": [str(exc)]}
    return run_codex_exec_review(request, execute=False).as_dict()


@mcp.tool()
def llm_review_run_tool(
    payload: dict[str, Any],
    execute: bool = False,
    model: str = DEFAULT_CODEX_MODEL,
    timeout_seconds: int = DEFAULT_TIMEOUT_SECONDS,
    working_directory: str = "",
    include_schema: bool = False,
    backend: str = "codex",
) -> dict[str, object]:
    """Run or dry-run the isolated LLM reviewer (`backend`: `codex` or `claude`). Dry-run is the default."""
    try:
        request = CodexExecReviewRequest.from_mapping(
            payload,
            codex_binary="codex",
            include_schema_in_prompt=include_schema,
            **_reviewer_options(model, timeout_seconds, working_directory, backend),
        )
    except ValueError as exc:
        return {"executed": False, "execution_status": "input_error", "valid": False, "errors": [str(exc)]}
    return run_codex_exec_review(request, execute=execute).as_dict()


@mcp.tool()
def llm_review_start_tool(
    payload: dict[str, Any],
    model: str = DEFAULT_CODEX_MODEL,
    timeout_seconds: int = DEFAULT_TIMEOUT_SECONDS,
    working_directory: str = "",
    include_schema: bool = False,
    backend: str = "codex",
) -> dict[str, object]:
    """Start the isolated LLM reviewer (`backend`: `codex` or `claude`) as a pollable background job."""
    try:
        request = CodexExecReviewRequest.from_mapping(
            payload,
            codex_binary="codex",
            include_schema_in_prompt=include_schema,
            **_reviewer_options(model, timeout_seconds, working_directory, backend),
        )
    except ValueError as exc:
        return {
            "job_id": None,
            "state": "input_error",
            "done": True,
            "running": False,
            "process_finished": False,
            "review_received": False,
            "response_state": "input_error",
            "valid": False,
            "errors": [str(exc)],
        }
    return _review_jobs.start(request, metadata={"kind": "llm_review"})


@mcp.tool()
def review_if_needed_start_tool(
    payload: dict[str, Any],
    model: str = DEFAULT_CODEX_MODEL,
    timeout_seconds: int = DEFAULT_TIMEOUT_SECONDS,
    working_directory: str = "",
    include_schema: bool = False,
    backend: str = "codex",
) -> dict[str, object]:
    """Start an isolated reviewer job only when review-if-needed escalation says it is useful."""
    try:
        options = _reviewer_options(model, timeout_seconds, working_directory, backend)
    except ValueError as exc:
        return {
            "job_id": None,
            "state": "input_error",
            "done": True,
            "running": False,
            "process_finished": False,
            "review_received": False,
            "response_state": "input_error",
            "valid": False,
            "errors": [str(exc)],
        }
    return start_review_if_needed_job(
        _review_jobs,
        payload,
        include_schema=include_schema,
        working_directory=options.pop("working_directory") or "",
        **options,
    )


@mcp.tool()
def llm_review_status_tool(job_id: str, include_result: bool = True, include_prompt: bool = False) -> dict[str, object]:
    """Return a background reviewer job state: running, completed, failed, timed_out, or not_found."""
    return _review_jobs.get(job_id, include_result=include_result, include_prompt=include_prompt)


@mcp.tool()
def review_if_needed_tool(
    payload: dict[str, Any],
    execute: bool = False,
    model: str = DEFAULT_CODEX_MODEL,
    timeout_seconds: int = DEFAULT_TIMEOUT_SECONDS,
    working_directory: str = "",
    include_schema: bool = False,
    backend: str = "codex",
) -> dict[str, object]:
    """Escalate deterministic audit uncertainty to the isolated reviewer when needed. Dry-run is the default."""
    try:
        options = _reviewer_options(model, timeout_seconds, working_directory, backend)
    except ValueError as exc:
        return {
            "escalation": None,
            "review_result": {
                "executed": False,
                "execution_status": "input_error",
                "valid": False,
                "errors": [str(exc)],
            },
        }
    return review_if_needed(
        payload,
        execute=execute,
        include_schema=include_schema,
        working_directory=options.pop("working_directory") or "",
        **options,
    )


@mcp.tool()
def acceptance_bundle_template_tool(payload: dict[str, Any]) -> dict[str, object]:
    """Build an acceptance review bundle scaffold for the final human decision."""
    try:
        return build_acceptance_review_bundle_template(payload)
    except ValueError as exc:
        return {"schema_version": "acceptance-review-bundle/v1", "input_error": str(exc)}


@mcp.tool()
def validate_acceptance_bundle_tool(bundle: dict[str, Any], strict: bool = True) -> dict[str, object]:
    """Validate an acceptance review bundle before a human final decision."""
    errors = validate_acceptance_review_bundle(bundle, strict=strict)
    return {"valid": not errors, "errors": errors}


def main() -> None:
    mcp.run()


if __name__ == "__main__":
    main()
