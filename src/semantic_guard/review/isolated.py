"""Single facade for isolated, candidate-only LLM reviewer execution."""

from __future__ import annotations

import os
from collections.abc import Mapping, Sequence
from typing import Any

from semantic_guard_workflow.escalation import review_if_needed
from semantic_guard_workflow.runtime.backends import (
    resolve_mcp_working_directory,
    validate_backend,
    validate_mcp_backend,
    validate_model,
    validate_timeout_seconds,
)
from semantic_guard_workflow.runtime.codex_exec import (
    DEFAULT_CODEX_MODEL,
    DEFAULT_TIMEOUT_SECONDS,
)
from semantic_guard_workflow.runtime.review import (
    CodexExecReviewRequest,
    run_codex_exec_review,
)
from semantic_guard_workflow.runtime.review_jobs import ReviewJobStore

REVIEW_ACTIONS = frozenset({"plan", "run", "start", "status", "if_needed"})


def _input_error(message: str, *, action: str) -> dict[str, Any]:
    if action == "start":
        return {
            "job_id": None,
            "state": "input_error",
            "done": True,
            "running": False,
            "process_finished": False,
            "review_received": False,
            "response_state": "input_error",
            "valid": False,
            "authority": "candidate_only",
            "errors": [message],
        }
    return {
        "executed": False,
        "execution_status": "input_error",
        "valid": False,
        "authority": "candidate_only",
        "errors": [message],
    }


def _tag_candidate_only(result: Mapping[str, Any]) -> dict[str, Any]:
    out = dict(result)
    out["authority"] = "candidate_only"
    return out


def run_independent_review(
    action: str = "plan",
    payload: Mapping[str, Any] | None = None,
    *,
    job_id: str = "",
    execute: bool = False,
    backend: str = "codex",
    model: str = DEFAULT_CODEX_MODEL,
    timeout_seconds: int = DEFAULT_TIMEOUT_SECONDS,
    working_directory: str = "",
    agent_command: Sequence[str] = (),
    agent_binary: str = "",
    include_schema: bool = False,
    include_result: bool = True,
    include_prompt: bool = False,
    mcp_mode: bool = False,
    job_store: ReviewJobStore | None = None,
) -> dict[str, Any]:
    """Dispatch isolated LLM review actions with strict pre-launch validation.

    All outputs are unconditionally marked ``authority="candidate_only"`` and
    never approve, reject, or clear a deterministic audit finding.
    """
    if action not in REVIEW_ACTIONS:
        return _input_error(
            f"unknown review action {action!r}; expected one of {sorted(REVIEW_ACTIONS)}",
            action=action,
        )

    # A background job always executes. Reject the request before admission
    # instead of queuing a job for a caller who asked for a preview.
    if action == "start" and execute is not True:
        return _input_error(
            "action='start' requires execute=true. Use action='plan' to preview.",
            action=action,
        )
    if action in ("run", "if_needed") and not isinstance(execute, bool):
        return _input_error("execute must be a boolean", action=action)

    store = job_store if job_store is not None else ReviewJobStore()
    if action == "status":
        if not job_id.strip():
            return _input_error("job_id is required for action='status'", action=action)
        return _tag_candidate_only(
            store.get(job_id.strip(), include_result=include_result, include_prompt=include_prompt)
        )

    try:
        if mcp_mode:
            validate_mcp_backend(backend)
            if agent_command:
                raise ValueError("agent_command is not permitted from MCP")
            resolved_workdir = resolve_mcp_working_directory(working_directory, os.environ)
        else:
            validate_backend(backend, agent_command=agent_command, agent_binary=agent_binary)
            resolved_workdir = working_directory or None
        validate_timeout_seconds(timeout_seconds)
        validate_model(model)
    except ValueError as exc:
        return _input_error(str(exc), action=action)

    body = dict(payload or {})
    if not body:
        return _input_error("payload is required for this review action", action=action)

    if action == "if_needed":
        try:
            res = review_if_needed(
                body,
                execute=execute,
                model=model,
                timeout_seconds=timeout_seconds,
                working_directory=resolved_workdir or "",
                include_schema=include_schema,
                backend=backend,
                agent_binary=agent_binary,
                agent_command=tuple(agent_command),
            )
        except ValueError as exc:
            return _input_error(str(exc), action=action)
        return _tag_candidate_only(res)

    try:
        request = CodexExecReviewRequest.from_mapping(
            body,
            model=model,
            timeout_seconds=timeout_seconds,
            working_directory=resolved_workdir,
            codex_binary=agent_binary or "codex",
            include_schema_in_prompt=include_schema,
            backend=backend,
            agent_binary=agent_binary,
            agent_command=tuple(agent_command),
        )
    except ValueError as exc:
        return _input_error(str(exc), action=action)

    if action == "plan":
        return _tag_candidate_only(run_codex_exec_review(request, execute=False).as_dict())
    if action == "run":
        return _tag_candidate_only(run_codex_exec_review(request, execute=execute).as_dict())
    # action == "start"
    return _tag_candidate_only(store.start(request, metadata={"kind": "independent_review"}))


__all__ = [
    "DEFAULT_CODEX_MODEL",
    "DEFAULT_TIMEOUT_SECONDS",
    "REVIEW_ACTIONS",
    "ReviewJobStore",
    "run_independent_review",
]
