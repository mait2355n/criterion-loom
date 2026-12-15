from __future__ import annotations

import argparse
import json
import re
import shlex
import sys
from pathlib import Path
from typing import NoReturn, Sequence

from semantic_guard_workflow.acceptance_review import (
    build_acceptance_review_bundle_template,
    load_acceptance_review_bundle_schema,
    validate_acceptance_review_bundle,
)
from semantic_guard_workflow.artifact_membership import audit_artifact_membership
from semantic_guard_workflow.runtime.backends import (
    BACKEND_CODEX,
    BACKENDS,
    COMMAND_PLACEHOLDERS,
    resolve_working_directory,
    validate_model,
    validate_timeout_seconds,
)
from semantic_guard_workflow.runtime.exploration import (
    DEFAULT_TIMEOUT_SECONDS as DEFAULT_EXPLORATION_TIMEOUT_SECONDS,
    CodexExecExplorationRequest,
    run_codex_exec_exploration,
)
from semantic_guard_workflow.runtime.review import (
    DEFAULT_TIMEOUT_SECONDS,
    CodexExecReviewRequest,
    run_codex_exec_review,
)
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
from semantic_guard_workflow.metamorphic import evaluate_metamorphic
from semantic_guard_workflow.llm_review import (
    CandidateGapReviewInput,
    build_candidate_gap_review_prompt,
    load_candidate_gap_review_schema,
    validate_candidate_gap_review,
)
from semantic_guard_workflow.models import load_audit_result_schema
from semantic_guard_workflow.japanese_morphology import SudachiMorphologyProvider
from semantic_guard_workflow.request_exploration_review import load_request_exploration_review_schema
from semantic_guard_workflow.rule_mapping import rule_detector_mappings, unmapped_rule_ids
from semantic_guard_workflow.rules import RULES
from semantic_guard_workflow.severity_profiles import PROFILE_NAMES, apply_severity_profile
from semantic_guard_workflow.traceability import build_trace_report


# Same value as the canonical CLI: the audit ran and its status met --fail-on.
EXIT_AUDIT_DISPOSITION = 3


def main(argv: Sequence[str] | None = None, *, prog: str = "semantic-guard-workflow") -> int | None:
    parser = argparse.ArgumentParser(prog=prog)
    subparsers = parser.add_subparsers(dest="command", required=True)

    _add_text_command(subparsers, "explore-request")
    _add_text_command(subparsers, "understand-target")
    _add_text_command(subparsers, "audit-request")
    _add_text_command(subparsers, "audit-decision-state")
    _add_text_command(subparsers, "audit-plan")
    _add_text_command(subparsers, "audit-diff")
    _add_text_command(subparsers, "finish-check")
    _add_text_command(subparsers, "audit-conventions")
    _add_artifact_membership_command(subparsers)
    _add_json_command(subparsers, "llm-review-prompt")
    subparsers.add_parser("llm-review-schema")
    subparsers.add_parser("request-exploration-review-schema")
    _add_llm_exploration_command(subparsers)
    _add_json_command(subparsers, "validate-llm-review")
    _add_llm_review_command(subparsers, "llm-review-command")
    _add_llm_review_command(subparsers, "llm-review-run")
    _add_review_if_needed_command(subparsers, "review-if-needed")
    _add_evaluate_fixtures_command(subparsers)
    _add_evaluate_metamorphic_command(subparsers)
    _add_doctor_command(subparsers)
    production = subparsers.add_parser(
        "audit-production", help="Check the origins and consumers of a production decision."
    )
    production.add_argument("--file", help="UTF-8 production-check/v1 JSON. Omit or use - for stdin.")
    scope = subparsers.add_parser("audit-claim-scope", help="Review source spans and changes to individual claims.")
    scope_input = scope.add_mutually_exclusive_group()
    scope_input.add_argument("--text", help="Japanese text to review for candidate interpretations.")
    scope_input.add_argument("--file", help="UTF-8 claim-scope/v1 JSON. Omit or use - for stdin.")
    _add_json_command(subparsers, "trace-report")
    subparsers.add_parser("audit-result-schema")
    subparsers.add_parser("rule-detector-map")
    subparsers.add_parser("conventions-catalog")
    subparsers.add_parser("acceptance-bundle-schema")
    _add_json_command(subparsers, "acceptance-bundle-template")
    _add_json_command(subparsers, "validate-acceptance-bundle")

    args = parser.parse_args(argv)
    if args.command == "llm-review-schema":
        print(json.dumps(load_candidate_gap_review_schema(), ensure_ascii=False, indent=2))
        return
    if args.command == "request-exploration-review-schema":
        print(json.dumps(load_request_exploration_review_schema(), ensure_ascii=False, indent=2))
        return
    if args.command == "acceptance-bundle-schema":
        print(json.dumps(load_acceptance_review_bundle_schema(), ensure_ascii=False, indent=2))
        return
    if args.command == "audit-result-schema":
        print(json.dumps(load_audit_result_schema(), ensure_ascii=False, indent=2))
        return
    if args.command == "conventions-catalog":
        print(json.dumps(load_conventions_catalog(), ensure_ascii=False, indent=2))
        return
    if args.command == "rule-detector-map":
        mappings = rule_detector_mappings()
        print(
            json.dumps(
                {
                    "rule_count": len(RULES),
                    "mapping_count": len(mappings),
                    "unmapped_rule_ids": unmapped_rule_ids(),
                    "mappings": mappings,
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        return
    if args.command == "llm-review-prompt":
        payload = _read_json_input(args)
        try:
            review_input = CandidateGapReviewInput.from_mapping(payload)
        except (ValueError, KeyError) as exc:
            _fail_input(str(exc))
        print(build_candidate_gap_review_prompt(review_input, include_schema=args.include_schema))
        return
    if args.command == "validate-llm-review":
        payload = _read_json_input(args)
        errors = validate_candidate_gap_review(payload)
        print(json.dumps({"valid": not errors, "errors": errors}, ensure_ascii=False, indent=2))
        if errors:
            raise SystemExit(1)
        return
    if args.command == "llm-explore-request":
        text = _read_input(args)
        payload = {
            "text": text,
            "context": args.context or "",
            "deterministic_exploration": explore_request(text, context=args.context or "", strict=not args.no_strict),
            "constraints": args.constraints or "",
            "non_goals": args.non_goals or "",
            "known_sources": args.known_sources or "",
        }
        try:
            working_directory = _reviewer_arguments(args)
            request = CodexExecExplorationRequest.from_mapping(
                payload,
                model=args.model or "",
                timeout_seconds=args.timeout_seconds,
                working_directory=working_directory,
                codex_binary=args.codex_binary,
                include_schema_in_prompt=args.include_schema,
                **_backend_kwargs(args),
            )
        except ValueError as exc:
            print(
                json.dumps(
                    {"executed": False, "execution_status": "input_error", "valid": False, "errors": [str(exc)]},
                    ensure_ascii=False,
                    indent=2,
                )
            )
            raise SystemExit(1) from exc
        result = run_codex_exec_exploration(request, execute=args.execute)
        print(json.dumps(result.as_dict(), ensure_ascii=False, indent=2))
        if result.executed and not result.valid:
            raise SystemExit(1)
        return
    if args.command == "llm-review-command":
        payload = _read_json_input(args)
        request = _codex_exec_request_from_args(payload, args)
        result = run_codex_exec_review(request, execute=False)
        print(json.dumps(result.as_dict(), ensure_ascii=False, indent=2))
        return
    if args.command == "llm-review-run":
        payload = _read_json_input(args)
        request = _codex_exec_request_from_args(payload, args)
        result = run_codex_exec_review(request, execute=args.execute)
        print(json.dumps(result.as_dict(), ensure_ascii=False, indent=2))
        if result.executed and not result.valid:
            raise SystemExit(1)
        return
    if args.command == "review-if-needed":
        payload = _read_json_input(args)
        try:
            working_directory = _reviewer_arguments(args)
        except ValueError as exc:
            _fail_input(str(exc))
        result = review_if_needed(
            payload,
            execute=args.execute,
            model=args.model or "",
            timeout_seconds=args.timeout_seconds,
            working_directory=working_directory or "",
            include_schema=args.include_schema,
            **_backend_kwargs(args),
        )
        print(json.dumps(result, ensure_ascii=False, indent=2))
        review_result = result.get("review_result")
        if args.execute and isinstance(review_result, dict) and review_result.get("executed") and not review_result.get("valid"):
            raise SystemExit(1)
        return
    if args.command == "evaluate-metamorphic":
        result = evaluate_metamorphic(args.path)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        if not result["passed"]:
            raise SystemExit(1)
        return
    if args.command == "evaluate-fixtures":
        result = evaluate_fixture_tree(args.path, include_passed=args.include_passed)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        if not result["total"]:
            # A tree with nothing to replay (a wrong path, an emptied directory) is not a pass.
            print(f"semantic-guard: error: no *.expected.json fixtures under {args.path}", file=sys.stderr)
            raise SystemExit(1)
        if result["failed"]:
            raise SystemExit(1)
        return
    if args.command == "doctor":
        result = run_doctor(args.project_root, run_fixtures=not args.no_fixtures)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        if result["status"] == "block":
            raise SystemExit(1)
        return
    if args.command == "audit-production":
        from semantic_guard_workflow.production.command import cli

        return cli(args.file)
    if args.command == "audit-claim-scope":
        from semantic_guard_workflow.claim_scope.command import cli

        return cli(args.text, args.file)
    if args.command == "trace-report":
        payload = _read_json_input(args)
        print(json.dumps(build_trace_report(payload), ensure_ascii=False, indent=2))
        return
    if args.command == "acceptance-bundle-template":
        payload = _read_json_input(args)
        try:
            bundle = build_acceptance_review_bundle_template(payload)
        except ValueError as exc:
            _fail_input(str(exc))
        print(json.dumps(bundle, ensure_ascii=False, indent=2))
        return
    if args.command == "validate-acceptance-bundle":
        payload = _read_json_input(args)
        errors = validate_acceptance_review_bundle(payload, strict=not args.no_strict)
        print(json.dumps({"valid": not errors, "errors": errors}, ensure_ascii=False, indent=2))
        if errors:
            raise SystemExit(1)
        return

    if args.command == "audit-artifact-membership":
        text = _read_input(args)
        production = None
        if args.production_file is not None:
            from semantic_guard_workflow.production.validation import MAX_BYTES, parse

            try:
                with Path(args.production_file).open("rb") as stream:
                    production = parse(stream.read(MAX_BYTES + 1))
                if not isinstance(production, dict):
                    raise ValueError("expected object")
            except (OSError, ValueError, RecursionError):
                _fail_input("unreadable or invalid production file")
        result = audit_artifact_membership(
            text,
            production=production,
            artifact_id=args.artifact_id or "",
            artifact_kind=args.artifact_kind or "document",
            purpose=args.purpose or "",
            audience=args.audience or "",
            intended_use=args.intended_use or "",
            required_elements=args.required_element,
            prohibited_elements=args.prohibited_element,
            publishable_context=args.publishable_context,
            evaluation_context=args.evaluation_context,
            audit_only_context=args.audit_only_context,
            non_exportable_context=args.non_exportable_context,
            strict=not args.no_strict,
        )
        result = apply_severity_profile(result, args.profile)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        if production is not None:
            checkpoint = result["details"]["production_checkpoint"]
            if checkpoint["status"] == "error":
                return 1 if checkpoint["error"]["code"] == "engine_unavailable" else 2
        return _disposition_exit(result, args.fail_on)

    text = _read_input(args)
    strict = not args.no_strict
    kind = args.kind or _default_kind(args.command)
    morphology_provider = None
    if args.command == "audit-request" and args.morphology == "sudachi":
        if kind != "requirement":
            parser.error("--morphology sudachi is supported only with --kind requirement")
        morphology_provider = SudachiMorphologyProvider()

    if args.command == "explore-request":
        result = explore_request(text, context=args.context or "", strict=strict)
    elif args.command == "understand-target":
        result = understand_target(text, context=args.context or "", strict=strict)
    elif args.command == "audit-request":
        result = audit_request(
            text,
            context=args.context or "",
            strict=strict,
            input_kind=kind,
            morphology_provider=morphology_provider,
        )
    elif args.command == "audit-decision-state":
        result = audit_decision_state(text, context=args.context or "", strict=strict, input_kind=kind)
    elif args.command == "audit-plan":
        try:
            result = audit_plan(text, request=args.request or "", context=args.context or "", strict=strict, input_kind=kind)
        except ValueError as exc:
            _fail_input(f"{exc} (--kind {kind})")
    elif args.command == "audit-diff":
        stdin_intent = ""
        if args.intent is None and args.text is None and args.file is None:
            text, stdin_intent = _extract_audit_diff_metadata(text)
        try:
            result = audit_diff(text, intent=args.intent or stdin_intent or "", context=args.context or "", strict=strict, input_kind=kind)
        except ValueError as exc:
            _fail_input(f"{exc} (--kind {kind})")
    elif args.command == "finish-check":
        result = finish_check(text, evidence=args.evidence or "", context=args.context or "", strict=strict)
    elif args.command == "audit-conventions":
        result = audit_conventions(text, context=args.context or "", strict=strict, input_kind=kind)
    else:
        raise SystemExit(f"unknown command: {args.command}")

    result = apply_severity_profile(result, args.profile)
    if args.command == "audit-request":
        result = apply_logical_trace_mode(result, args.logical_trace)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return _disposition_exit(result, args.fail_on)


def _disposition_exit(result: object, fail_on: str) -> int:
    """Map the audit status to an exit code only when the caller asked for it.

    The JSON has already been written. Without ``--fail-on`` a completed audit
    exits 0 whatever its status, as before.
    """
    status = result.get("status") if isinstance(result, dict) else None
    if fail_on == "warn" and status in {"warn", "block"}:
        return EXIT_AUDIT_DISPOSITION
    if fail_on == "block" and status == "block":
        return EXIT_AUDIT_DISPOSITION
    return 0


def _add_fail_on(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--fail-on",
        choices=("never", "warn", "block"),
        default="never",
        help=(
            "Exit with code 3 after writing the JSON when the audit status meets this threshold. "
            "Default: never (a completed audit exits 0 whatever its status)."
        ),
    )


def _add_text_command(subparsers: argparse._SubParsersAction[argparse.ArgumentParser], name: str) -> None:
    parser = subparsers.add_parser(name)
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--text", help="Text to audit.")
    source.add_argument("--file", help="File to audit. Reads stdin when neither --text nor --file is provided.")
    parser.add_argument("--context", help="Optional contextual text.")
    parser.add_argument("--request", help="Optional request text for audit-plan.")
    parser.add_argument("--intent", help="Optional request or plan text for audit-diff.")
    parser.add_argument("--evidence", help="Optional evidence text for finish-check.")
    parser.add_argument(
        "--kind",
        choices=["requirement", "plan", "document", "diff-summary"],
        help="Input kind. Defaults depend on the command.",
    )
    parser.add_argument("--no-strict", action="store_true", help="Downgrade strict blockers where possible.")
    parser.add_argument("--profile", choices=PROFILE_NAMES, default="default", help="Severity profile to apply to findings.")
    _add_fail_on(parser)
    if name == "audit-request":
        parser.add_argument(
            "--morphology",
            choices=["none", "sudachi"],
            default="none",
            help="Optional source-aligned morphology signal provider. Default: none.",
        )
        parser.add_argument(
            "--logical-trace",
            choices=["summary", "full", "none"],
            default="summary",
            help="Logical trace output detail for audit-request. Default: summary.",
        )


def _add_artifact_membership_command(
    subparsers: argparse._SubParsersAction[argparse.ArgumentParser],
) -> None:
    parser = subparsers.add_parser("audit-artifact-membership")
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--text", help="Final artifact text to audit.")
    source.add_argument("--file", help="Final artifact file. Reads stdin when neither --text nor --file is provided.")
    parser.add_argument("--production-file", help="Optional production-check/v1 JSON for this exact artifact.")
    parser.add_argument("--artifact-id", help="Stable caller-declared artifact entity id.")
    parser.add_argument("--artifact-kind", default="document", help="Artifact kind label. Default: document.")
    parser.add_argument("--purpose", help="Declared artifact purpose.")
    parser.add_argument("--audience", help="Declared artifact audience.")
    parser.add_argument("--intended-use", help="Declared reader decision or use.")
    parser.add_argument("--required-element", action="append", default=[], help="Repeatable content that must be retained.")
    parser.add_argument("--prohibited-element", action="append", default=[], help="Repeatable content prohibited from the final body.")
    parser.add_argument(
        "--publishable-context",
        action="append",
        default=[],
        help="Repeatable production context allowed to appear in the artifact.",
    )
    parser.add_argument(
        "--evaluation-context",
        action="append",
        default=[],
        help="Repeatable context usable for evaluation but not publication authority.",
    )
    parser.add_argument(
        "--audit-only-context",
        action="append",
        default=[],
        help="Repeatable context that belongs only in the audit bundle.",
    )
    parser.add_argument(
        "--non-exportable-context",
        action="append",
        default=[],
        help="Repeatable context that must not be copied to artifact or audit export.",
    )
    parser.add_argument(
        "--no-strict",
        action="store_true",
        help="Downgrade missing or conflicted artifact-contract blockers where possible.",
    )
    parser.add_argument("--profile", choices=PROFILE_NAMES, default="default", help="Severity profile to apply to findings.")
    _add_fail_on(parser)


def _add_json_command(subparsers: argparse._SubParsersAction[argparse.ArgumentParser], name: str) -> None:
    parser = subparsers.add_parser(name)
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--text", help="JSON text.")
    source.add_argument("--file", help="JSON file. Reads stdin when neither --text nor --file is provided.")
    if name == "llm-review-prompt":
        parser.add_argument("--include-schema", action="store_true", help="Append the output JSON schema to the prompt.")
    if name == "validate-acceptance-bundle":
        parser.add_argument("--no-strict", action="store_true", help="Validate shape without requiring final-review evidence completeness.")


def _add_llm_exploration_command(subparsers: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    parser = subparsers.add_parser("llm-explore-request")
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--text", help="Open-ended idea or request text to explore.")
    source.add_argument("--file", help="File containing an open-ended idea or request. Reads stdin when neither --text nor --file is provided.")
    parser.add_argument("--context", help="Optional contextual text.")
    parser.add_argument("--constraints", help="Known constraints to pass to the exploration reviewer.")
    parser.add_argument("--non-goals", help="Known non-goals to pass to the exploration reviewer.")
    parser.add_argument("--known-sources", help="Known source list or evidence notes available to the reviewer.")
    parser.add_argument("--no-strict", action="store_true", help="Downgrade strict blockers in the deterministic preflight.")
    parser.add_argument("--model", default=None, help=_MODEL_HELP)
    parser.add_argument(
        "--timeout-seconds",
        type=int,
        default=DEFAULT_EXPLORATION_TIMEOUT_SECONDS,
        help="Timeout for the reviewer process when --execute is used.",
    )
    parser.add_argument("--working-directory", help="Working directory for the reviewer process (also passed to codex exec with --cd).")
    parser.add_argument("--codex-binary", default="codex", help="Codex executable to run (backend codex only).")
    _add_backend_arguments(parser)
    parser.add_argument("--include-schema", action="store_true", help="Append the output JSON schema to the prompt.")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true", help="Default. Build prompt and command without running the reviewer.")
    mode.add_argument("--execute", action="store_true", help="Run the reviewer and validate its JSON output.")


def _add_llm_review_command(subparsers: argparse._SubParsersAction[argparse.ArgumentParser], name: str) -> None:
    parser = subparsers.add_parser(name)
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--text", help="JSON review bundle.")
    source.add_argument("--file", help="JSON review bundle file. Reads stdin when neither --text nor --file is provided.")
    parser.add_argument("--model", default=None, help=_MODEL_HELP)
    parser.add_argument(
        "--timeout-seconds",
        type=int,
        default=DEFAULT_TIMEOUT_SECONDS,
        help="Timeout for the reviewer process when --execute is used.",
    )
    parser.add_argument("--working-directory", help="Working directory for the reviewer process (also passed to codex exec with --cd).")
    parser.add_argument("--codex-binary", default="codex", help="Codex executable to run (backend codex only).")
    _add_backend_arguments(parser)
    parser.add_argument("--include-schema", action="store_true", help="Append the output JSON schema to the prompt.")
    if name == "llm-review-run":
        mode = parser.add_mutually_exclusive_group()
        mode.add_argument("--dry-run", action="store_true", help="Build command and prompt without running the reviewer.")
        mode.add_argument("--execute", action="store_true", help="Run the reviewer and validate its JSON output.")


def _add_review_if_needed_command(subparsers: argparse._SubParsersAction[argparse.ArgumentParser], name: str) -> None:
    parser = subparsers.add_parser(name)
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--text", help="JSON escalation bundle.")
    source.add_argument("--file", help="JSON escalation bundle file. Reads stdin when neither --text nor --file is provided.")
    parser.add_argument("--model", default=None, help=_MODEL_HELP)
    parser.add_argument(
        "--timeout-seconds",
        type=int,
        default=DEFAULT_TIMEOUT_SECONDS,
        help="Timeout for the reviewer process when --execute is used.",
    )
    parser.add_argument("--working-directory", help="Working directory for the reviewer process (also passed to codex exec with --cd).")
    parser.add_argument("--include-schema", action="store_true", help="Append the output JSON schema to the prompt.")
    _add_backend_arguments(parser)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true", help="Default. Build command and prompt only when escalation is needed.")
    mode.add_argument("--execute", action="store_true", help="Run the reviewer only when escalation is needed.")


def _add_evaluate_fixtures_command(subparsers: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    parser = subparsers.add_parser("evaluate-fixtures")
    parser.add_argument(
        "--path",
        default=str(DEFAULT_FIXTURE_ROOT),
        help="Fixture root containing *.expected.json files.",
    )
    parser.add_argument("--include-passed", action="store_true", help="Include passed fixture rows in `results`.")


def _add_evaluate_metamorphic_command(subparsers: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    parser = subparsers.add_parser(
        "evaluate-metamorphic",
        help="Check verdict invariance under semantics-preserving rewrites and rule sensitivity to field deletion.",
    )
    parser.add_argument(
        "--path",
        default=str(DEFAULT_FIXTURE_ROOT),
        help="Fixture root containing *.expected.json files.",
    )


def _add_doctor_command(subparsers: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    parser = subparsers.add_parser("doctor")
    parser.add_argument("--project-root", default=".", help="Project checkout root to inspect.")
    parser.add_argument("--no-fixtures", action="store_true", help="Skip fixture evaluation.")


_MODEL_HELP = "Model for the isolated reviewer. Defaults to the selected backend's default model."


def _add_backend_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--backend",
        choices=BACKENDS,
        default=BACKEND_CODEX,
        help="Reviewer agent: codex (default), claude (Claude Code `claude -p`), or command (operator template).",
    )
    parser.add_argument("--agent-binary", default="", help="Executable for the selected preset backend. Defaults to the backend's own CLI.")
    parser.add_argument(
        "--agent-command",
        default="",
        help=(
            "Argument template for backend command, split using POSIX shell quoting on every OS. "
            "Quote Windows paths to preserve backslashes. The prompt is sent on stdin and "
            f"stdout must be one JSON object. Placeholders: {', '.join(COMMAND_PLACEHOLDERS)}."
        ),
    )


def _backend_kwargs(args: argparse.Namespace) -> dict[str, object]:
    agent_command: list[str] = []
    if args.agent_command:
        try:
            agent_command = shlex.split(args.agent_command, posix=True)
        except ValueError as exc:
            _fail_input(f"invalid --agent-command: {exc}")
    return {"backend": args.backend, "agent_binary": args.agent_binary, "agent_command": agent_command}


def _read_input(args: argparse.Namespace) -> str:
    if args.text is not None:
        return args.text
    try:
        if getattr(args, "production_file", None) is not None:
            # A production focus names code points in the original artifact. Universal
            # newline handling would shift every offset after a CRLF.
            if args.file is not None:
                return Path(args.file).read_bytes().decode("utf-8")
            if hasattr(sys.stdin, "buffer"):
                return sys.stdin.buffer.read().decode("utf-8")
        if args.file is not None:
            return Path(args.file).read_text(encoding="utf-8")
        return sys.stdin.read()
    except (OSError, UnicodeError) as exc:
        _fail_input(f"cannot read input: {exc}")


def _fail_input(message: str) -> NoReturn:
    print(f"semantic-guard: error: {message}", file=sys.stderr)
    raise SystemExit(2)


def _extract_audit_diff_metadata(text: str) -> tuple[str, str]:
    lines = text.splitlines(keepends=True)
    for index, line in enumerate(lines):
        if not line.strip():
            continue
        match = re.match(r"^[ \t]*Intent[:：][ \t]*(?P<intent>.+?)\s*$", line)
        if not match:
            return text, ""
        intent = match.group("intent").strip()
        if not intent:
            return text, ""
        return "".join(lines[:index] + lines[index + 1 :]), intent
    return text, ""


def _read_json_input(args: argparse.Namespace) -> dict[str, object]:
    raw = _read_input(args)
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError as exc:
        _fail_input(f"invalid JSON input: {exc}")
    if not isinstance(payload, dict):
        _fail_input("JSON input must be an object")
    return payload


def _reviewer_arguments(args: argparse.Namespace) -> str | None:
    """Check the reviewer options before anything is decided or started; return the real working directory.

    Raises ``ValueError`` naming the offending command-line option.
    """
    validate_timeout_seconds(args.timeout_seconds, name="--timeout-seconds")
    validate_model(args.model or "", name="--model")
    return resolve_working_directory(args.working_directory, name="--working-directory")


def _codex_exec_request_from_args(payload: dict[str, object], args: argparse.Namespace) -> CodexExecReviewRequest:
    try:
        working_directory = _reviewer_arguments(args)
    except ValueError as exc:
        _fail_input(str(exc))
    try:
        return CodexExecReviewRequest.from_mapping(
            payload,
            model=args.model or "",
            timeout_seconds=args.timeout_seconds,
            working_directory=working_directory,
            codex_binary=args.codex_binary,
            include_schema_in_prompt=args.include_schema,
            **_backend_kwargs(args),
        )
    except (ValueError, KeyError) as exc:
        _fail_input(str(exc))


def _default_kind(command: str) -> str:
    if command == "audit-plan":
        return "plan"
    if command == "audit-diff":
        return "diff-summary"
    if command in {"explore-request", "understand-target", "audit-decision-state", "finish-check"}:
        return "document"
    if command == "audit-conventions":
        return "document"
    return "requirement"


if __name__ == "__main__":
    raise SystemExit(main())
