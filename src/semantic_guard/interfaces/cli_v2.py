"""Single unified v2 CLI for Criterion Loom (semantic-guard) with lazy imports."""

from __future__ import annotations

import argparse
import json
import re
import shlex
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from semantic_guard._version import __version__

EXIT_OK = 0
EXIT_RUNTIME_ERROR = 1
EXIT_USAGE_ERROR = 2
EXIT_DISPOSITION_FAIL = 3

_SPEC_MODE_CHOICES: tuple[str, ...] = (
    "artifact_membership",
    "conventions",
    "decision_state",
    "direction_binding",
    "document",
    "explore",
    "requirement",
    "requirement_relations",
    "understand",
)
_SCHEMA_NAME_CHOICES: tuple[str, ...] = (
    "acceptance-packet",
    "audit-envelope",
    "execution-receipt",
)
_DEFAULT_CODEX_MODEL = "gpt-5.4-mini"
_DEFAULT_TIMEOUT_SECONDS = 180


def _emit_json(payload: Any) -> None:
    print(json.dumps(payload, ensure_ascii=False, indent=2))


def _diag(message: str) -> None:
    print(f"semantic-guard: error: {message}", file=sys.stderr)


def _read_text(args: argparse.Namespace) -> str:
    if getattr(args, "text", None) is not None:
        return str(args.text)
    path: Path | None = getattr(args, "file", None)
    if path is not None:
        return path.read_text(encoding="utf-8")
    return sys.stdin.read()


def _read_json_obj(path_or_text: Path | str, *, is_path: bool = True) -> dict[str, Any]:
    from semantic_guard.core.strict_schema import StrictSchemaError, strict_json_loads

    raw = path_or_text.read_text(encoding="utf-8") if is_path else str(path_or_text)
    parsed = strict_json_loads(raw)
    if not isinstance(parsed, dict):
        raise StrictSchemaError("Expected a JSON object")
    return parsed


def _check_fail_on(disposition: str, fail_on: str) -> int:
    if fail_on == "never":
        return EXIT_OK
    if fail_on == "warn" and disposition in {"warn", "block"}:
        return EXIT_DISPOSITION_FAIL
    if fail_on == "block" and disposition == "block":
        return EXIT_DISPOSITION_FAIL
    return EXIT_OK


def _add_input_args(parser: argparse.ArgumentParser) -> None:
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--text", help="Inline UTF-8 input text.")
    group.add_argument("--file", type=Path, help="UTF-8 input file (reads stdin when omitted).")


def _add_common_audit_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--context", default="", help="Optional auxiliary context.")
    parser.add_argument("--profile", default="default", help="Severity profile.")
    parser.add_argument("--relaxed", action="store_true", help="Use relaxed strict=False mode.")
    parser.add_argument("--recorded-at", default=None, help="Explicit RFC 3339 timestamp.")
    parser.add_argument(
        "--fail-on",
        choices=("never", "warn", "block"),
        default="never",
        help="Return exit code 3 after emitting JSON when disposition meets this threshold.",
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="semantic-guard")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    p_spec = sub.add_parser("spec", help="Audit specifications, requirements, direction binding, or conventions.")
    p_spec.add_argument("--mode", choices=_SPEC_MODE_CHOICES, default="requirement")
    _add_input_args(p_spec)
    p_spec.add_argument("--morphology", choices=("none", "sudachi"), default="none")
    p_spec.add_argument("--dependency", choices=("none", "ginza"), default="none")
    p_spec.add_argument("--llm-candidates", type=Path, default=None)
    _add_common_audit_args(p_spec)

    p_plan = sub.add_parser("plan", help="Audit an implementation plan.")
    _add_input_args(p_plan)
    p_plan.add_argument("--request", default="")
    _add_common_audit_args(p_plan)

    p_change = sub.add_parser("change", help="Audit a live git diff or supplied unified diff.")
    p_change.add_argument("--repo-root", type=Path, default=None)
    p_change.add_argument("--base-ref", default=None)
    p_change.add_argument("--staged", action="store_true")
    p_change.add_argument("--diff-file", type=Path, default=None)
    p_change.add_argument("--text", default=None)
    p_change.add_argument("--intent", default="")
    p_change.add_argument("--scope", action="append", default=[], help="Declared allowed path/pattern (repeatable).")
    _add_common_audit_args(p_change)

    p_done = sub.add_parser("completion", help="Audit completion claims against execution receipts.")
    _add_input_args(p_done)
    p_done.add_argument("--evidence-text", default="")
    p_done.add_argument("--receipt", type=Path, action="append", default=[], help="Verified receipt JSON file (repeatable).")
    p_done.add_argument("--expected-sha", default=None)
    p_done.add_argument(
        "--require-receipt",
        action="store_true",
        help="Block completion (disposition=block) when no execution receipt is supplied.",
    )
    _add_common_audit_args(p_done)

    p_exec = sub.add_parser("exec", help="Execute a command and emit a tamper-evident execution receipt.")
    p_exec.add_argument("--cwd", type=Path, default=None)
    p_exec.add_argument("--timeout-seconds", type=float, default=120.0)
    p_exec.add_argument("--out", type=Path, default=None, help="Optional file path to save receipt JSON.")
    p_exec.add_argument("cmd", nargs=argparse.REMAINDER, help="Command to execute after '--'.")

    p_claims = sub.add_parser(
        "claims",
        help="Run formal claim_scope, production, or invalidation checks.",
        description="Use --text with a Japanese decision for claim_scope, or a JSON object for any kind. "
        "Files and stdin always take a JSON object.",
    )
    p_claims.add_argument("--kind", choices=("claim_scope", "production", "invalidation"), required=True)
    _add_input_args(p_claims)
    p_claims.add_argument("--no-lean", action="store_true")
    p_claims.add_argument("--force-source", action="store_true")
    p_claims.add_argument("--recorded-at", default=None)
    p_claims.add_argument("--fail-on", choices=("never", "warn", "block"), default="never")

    p_repair = sub.add_parser("repair", help="Compare before/after v2 audit envelopes.")
    p_repair.add_argument("--before", type=Path, required=True)
    p_repair.add_argument("--after", type=Path, required=True)
    p_repair.add_argument("--note", default="")
    p_repair.add_argument("--recorded-at", default=None)
    p_repair.add_argument("--fail-on", choices=("never", "warn", "block"), default="never")

    p_trace = sub.add_parser("trace", help="Validate lifecycle trace and reverse-dependency invalidation.")
    p_trace.add_argument("--file", type=Path, required=True)
    p_trace.add_argument("--no-lean", action="store_true")
    p_trace.add_argument("--recorded-at", default=None)
    p_trace.add_argument("--fail-on", choices=("never", "warn", "block"), default="never")

    p_rev = sub.add_parser("review", help="Build or execute an isolated candidate-only LLM review.")
    p_rev.add_argument("--action", choices=("plan", "run", "if_needed"), default="plan")
    p_rev.add_argument("--file", type=Path, required=True)
    p_rev.add_argument("--backend", choices=("codex", "claude", "command"), default="codex")
    p_rev.add_argument("--model", default=_DEFAULT_CODEX_MODEL)
    p_rev.add_argument("--timeout-seconds", type=int, default=_DEFAULT_TIMEOUT_SECONDS)
    p_rev.add_argument("--working-directory", default="")
    p_rev.add_argument("--agent-command", default="")
    p_rev.add_argument("--agent-binary", default="")
    p_rev.add_argument("--execute", action="store_true")

    p_acc = sub.add_parser("acceptance", help="Build or validate a human acceptance packet.")
    p_acc.add_argument("--action", choices=("build", "validate"), required=True)
    p_acc.add_argument("--file", type=Path, required=True)
    p_acc.add_argument("--relaxed", action="store_true")

    p_schema = sub.add_parser("schema", help="Print a closed v2 JSON schema.")
    p_schema.add_argument("name", choices=_SCHEMA_NAME_CHOICES, default="audit-envelope", nargs="?")

    sub.add_parser("kernel-build", help="Compile the unified Lean 4 kernel into the local cache.")

    p_verify = sub.add_parser(
        "verify",
        help="Check installed schemas, Lean files and the bundled vocabulary lock.",
        description="Check installed schemas, Lean files and the bundled vocabulary lock. No network access or Lean installation required.",
    )
    # Retain the previous spellings only to report where these checks moved.
    p_verify.add_argument("--fixtures", action="store_true", help=argparse.SUPPRESS)
    p_verify.add_argument("--metamorphic", action="store_true", help=argparse.SUPPRESS)

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    try:
        args = parser.parse_args(list(argv) if argv is not None else None)
    except SystemExit as exc:
        code = exc.code
        return int(code) if isinstance(code, int) else EXIT_USAGE_ERROR

    try:
        cmd = args.command
        if cmd == "schema":
            from semantic_guard.core.envelope import load_v2_schema

            _emit_json(load_v2_schema(args.name))
            return EXIT_OK

        if cmd == "verify":
            from semantic_guard.quality.verify import run_quality_checks

            result = run_quality_checks(
                include_fixtures=bool(args.fixtures),
                include_metamorphic=bool(args.metamorphic),
            )
            _emit_json(result)
            if args.fixtures or args.metamorphic:
                return EXIT_USAGE_ERROR
            return EXIT_OK if result["ok"] else EXIT_RUNTIME_ERROR

        if cmd == "kernel-build":
            from semantic_guard.formal import KernelError, build_native_kernel

            try:
                exe = build_native_kernel()
                _emit_json({"ok": True, "executable": str(exe)})
                return EXIT_OK
            except KernelError as exc:
                _emit_json({"ok": False, "error": str(exc)})
                return EXIT_RUNTIME_ERROR

        if cmd == "exec":
            from semantic_guard.evidence.receipt import capture_command_receipt

            command = list(args.cmd)
            if command and command[0] == "--":
                command = command[1:]
            if not command:
                _diag("exec requires a command after '--'")
                return EXIT_USAGE_ERROR
            receipt = capture_command_receipt(
                command,
                cwd=args.cwd,
                timeout_seconds=args.timeout_seconds,
            )
            if args.out is not None:
                args.out.parent.mkdir(parents=True, exist_ok=True)
                args.out.write_text(
                    json.dumps(receipt, ensure_ascii=False, indent=2),
                    encoding="utf-8",
                )
            _emit_json(receipt)
            return EXIT_OK

        if cmd == "spec":
            text = _read_text(args)
            if args.mode == "direction_binding":
                from semantic_guard.audit.direction import audit_direction_binding_v2
                from semantic_guard.nlp.providers import build_morphology_provider

                env = audit_direction_binding_v2(
                    text,
                    context=args.context,
                    morphology_provider=build_morphology_provider(args.morphology),
                    recorded_at=args.recorded_at,
                )
            elif args.mode == "requirement_relations":
                from semantic_guard.audit.requirement import audit_requirement_v2
                from semantic_guard.nlp.providers import (
                    build_dependency_provider,
                    build_morphology_provider,
                )

                llm_bundle = (
                    _read_json_obj(args.llm_candidates) if args.llm_candidates is not None else None
                )
                env = audit_requirement_v2(
                    text,
                    morphology_provider=build_morphology_provider(args.morphology),
                    dependency_provider=build_dependency_provider(args.dependency),
                    llm_candidate_bundle=llm_bundle,
                    recorded_at=args.recorded_at,
                )
            else:
                from semantic_guard.audit.spec import audit_spec_v2
                from semantic_guard.nlp.providers import (
                    build_dependency_provider,
                    build_morphology_provider,
                )

                llm_bundle = (
                    _read_json_obj(args.llm_candidates) if args.llm_candidates is not None else None
                )
                env = audit_spec_v2(
                    text,
                    mode=args.mode,
                    context=args.context,
                    strict=not args.relaxed,
                    profile=args.profile,
                    morphology_provider=build_morphology_provider(args.morphology),
                    dependency_provider=build_dependency_provider(args.dependency),
                    llm_candidate_bundle=llm_bundle,
                    recorded_at=args.recorded_at,
                )
            _emit_json(env)
            return _check_fail_on(env["disposition"], args.fail_on)

        if cmd == "plan":
            from semantic_guard.audit.plan import audit_plan_v2

            env = audit_plan_v2(
                _read_text(args),
                request=args.request,
                context=args.context,
                strict=not args.relaxed,
                profile=args.profile,
                recorded_at=args.recorded_at,
            )
            _emit_json(env)
            return _check_fail_on(env["disposition"], args.fail_on)

        if cmd == "change":
            from semantic_guard.audit.change import audit_change_v2

            diff_text = ""
            if args.diff_file is not None:
                diff_text = args.diff_file.read_text(encoding="utf-8")
            elif args.text is not None:
                diff_text = str(args.text)
            elif args.repo_root is None:
                diff_text = sys.stdin.read()
            env = audit_change_v2(
                diff=diff_text,
                repo_root=args.repo_root,
                base_ref=args.base_ref,
                staged=bool(args.staged),
                intent=args.intent,
                declared_scope=tuple(args.scope),
                context=args.context,
                strict=not args.relaxed,
                profile=args.profile,
                recorded_at=args.recorded_at,
            )
            _emit_json(env)
            return _check_fail_on(env["disposition"], args.fail_on)

        if cmd == "completion":
            from semantic_guard.audit.completion import audit_completion_v2

            receipts = [_read_json_obj(path) for path in args.receipt]
            env = audit_completion_v2(
                _read_text(args),
                evidence_text=args.evidence_text,
                receipts=receipts,
                expected_git_head_sha=args.expected_sha,
                require_receipt=bool(args.require_receipt),
                context=args.context,
                strict=not args.relaxed,
                profile=args.profile,
                recorded_at=args.recorded_at,
            )
            _emit_json(env)
            return _check_fail_on(env["disposition"], args.fail_on)

        if cmd == "claims":
            from semantic_guard.audit.formal_claims import (
                audit_claim_scope_v2,
                audit_invalidation_v2,
                audit_production_v2,
            )

            raw = _read_text(args)
            # Preserve strict JSON handling, including duplicate-key rejection.
            # Only an explicit --text on the decision route accepts prose.
            if (
                args.kind == "claim_scope"
                and args.text is not None
                and not raw.lstrip("\ufeff \t\r\n").startswith(("{", "[", '"'))
                and re.search(r"[ぁ-ゖァ-ヺ一-龯]", raw)
            ):
                payload = {"text": raw}
            else:
                payload = _read_json_obj(raw, is_path=False)
            if args.kind == "claim_scope":
                env = audit_claim_scope_v2(payload, force_source=args.force_source, recorded_at=args.recorded_at)
            elif args.kind == "production":
                env = audit_production_v2(payload, force_source=args.force_source, recorded_at=args.recorded_at)
            else:
                edges = [(str(e[0]), str(e[1])) for e in (payload.get("edges") or [])]
                changed = [str(item) for item in (payload.get("changed") or [])]
                env = audit_invalidation_v2(
                    edges,
                    changed,
                    use_lean=not args.no_lean,
                    force_source=args.force_source,
                    recorded_at=args.recorded_at,
                )
            _emit_json(env)
            return _check_fail_on(env["disposition"], args.fail_on)

        if cmd == "repair":
            from semantic_guard.audit.repair_trace import audit_repair_cycle_v2

            before = _read_json_obj(args.before)
            after = _read_json_obj(args.after)
            env = audit_repair_cycle_v2(before, after, repair_note=args.note, recorded_at=args.recorded_at)
            _emit_json(env)
            return _check_fail_on(env["disposition"], args.fail_on)

        if cmd == "trace":
            from semantic_guard.audit.repair_trace import audit_lifecycle_trace_v2

            body = _read_json_obj(args.file)
            edges = [(str(e[0]), str(e[1])) for e in (body.get("dependency_edges") or [])]
            env = audit_lifecycle_trace_v2(
                body.get("stages") or {},
                dependency_edges=edges,
                changed_stages=body.get("changed_stages") or (),
                use_lean=not args.no_lean,
                recorded_at=args.recorded_at,
            )
            _emit_json(env)
            return _check_fail_on(env["disposition"], args.fail_on)

        if cmd == "review":
            from semantic_guard.review.isolated import run_independent_review

            payload = _read_json_obj(args.file)
            agent_cmd = shlex.split(args.agent_command) if args.agent_command else ()
            res = run_independent_review(
                action=args.action,
                payload=payload,
                execute=bool(args.execute),
                backend=args.backend,
                model=args.model,
                timeout_seconds=args.timeout_seconds,
                working_directory=args.working_directory,
                agent_command=agent_cmd,
                agent_binary=args.agent_binary,
                mcp_mode=False,
            )
            _emit_json(res)
            return EXIT_USAGE_ERROR if res.get("execution_status") == "input_error" else EXIT_OK

        if cmd == "acceptance":
            from semantic_guard.audit.acceptance import (
                build_acceptance_packet_v2,
                validate_acceptance_packet_v2,
            )

            body = _read_json_obj(args.file)
            if args.action == "build":
                packet = build_acceptance_packet_v2(
                    original_request=str(body.get("original_request", "")),
                    artifact_kind=str(body.get("artifact_kind", "change")),
                    artifact_reference=str(body.get("artifact_reference", "")),
                    artifact_summary=str(body.get("artifact_summary", "")),
                    envelopes=body.get("envelopes") or (),
                    receipts=body.get("receipts") or (),
                    residual_risks=body.get("residual_risks") or (),
                )
                _emit_json(packet)
                return EXIT_OK
            verified = validate_acceptance_packet_v2(body, strict=not args.relaxed)
            _emit_json({"valid": True, "packet": verified})
            return EXIT_OK

        _diag(f"unsupported command: {cmd}")
        return EXIT_USAGE_ERROR
    except (OSError, ValueError) as exc:
        _diag(str(exc))
        return EXIT_USAGE_ERROR


if __name__ == "__main__":
    raise SystemExit(main())
