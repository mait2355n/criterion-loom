"""Human acceptance packet builder and strict validator (v2)."""

from __future__ import annotations

import copy
import uuid
from collections.abc import Mapping, Sequence
from datetime import datetime, timezone
from typing import Any

from semantic_guard.core.envelope import (
    validate_against_v2_schema,
    validate_audit_envelope,
)
from semantic_guard.core.strict_schema import StrictSchemaError, sha256_canonical
from semantic_guard.evidence import verify_execution_receipt

ACCEPTANCE_PACKET_SCHEMA_VERSION = "semantic-guard-acceptance-packet/v2"
DECIDED_STATUSES = frozenset({"accept", "request_revision", "defer", "rejected"})


class AcceptancePacketError(ValueError):
    """Raised when an acceptance packet fails schema, digest, or decision-completeness checks."""


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def build_acceptance_packet_v2(
    *,
    original_request: str = "",
    artifact_kind: str = "change",
    artifact_reference: str = "",
    artifact_summary: str = "",
    envelopes: Sequence[Mapping[str, Any]] = (),
    receipts: Sequence[Mapping[str, Any]] = (),
    residual_risks: Sequence[str] = (),
    packet_id: str | None = None,
    created_at: str | None = None,
) -> dict[str, Any]:
    """Aggregate sealed audit envelopes and execution receipts for final human judgment."""
    env_refs: list[dict[str, Any]] = []
    open_findings: list[dict[str, Any]] = []
    open_unknowns: list[dict[str, Any]] = []
    decisions: list[dict[str, Any]] = []

    for raw_env in envelopes:
        env = validate_audit_envelope(raw_env)
        env_refs.append(
            {
                "audit_id": env["audit_id"],
                "audit_kind": env["audit_kind"],
                "disposition": env["disposition"],
                "envelope_digest": copy.deepcopy(env["envelope_digest"]),
            }
        )
        for finding in env.get("findings") or ():
            open_findings.append(
                {
                    "audit_id": env["audit_id"],
                    "finding_id": finding["finding_id"],
                    "rule_id": finding["rule_id"],
                    "severity": finding["severity"],
                    "message": finding["message"],
                }
            )
        for unk in env.get("unknowns") or ():
            open_unknowns.append(
                {
                    "audit_id": env["audit_id"],
                    "unknown_id": unk["unknown_id"],
                    "question": unk["question"],
                    "blocking": bool(unk["blocking"]),
                }
            )
        for dec in env.get("human_decisions_required") or ():
            decisions.append(
                {
                    "audit_id": env["audit_id"],
                    "decision_id": dec["decision_id"],
                    "prompt": dec["prompt"],
                    "options": list(dec["options"]),
                    "blocking": bool(dec["blocking"]),
                }
            )

    receipt_refs: list[dict[str, Any]] = []
    for raw_receipt in receipts:
        rec = verify_execution_receipt(raw_receipt)
        receipt_refs.append(
            {
                "receipt_id": rec["receipt_id"],
                "exit_code": rec["exit_code"],
                "timed_out": bool(rec["timed_out"]),
                "receipt_digest": copy.deepcopy(rec["receipt_digest"]),
            }
        )

    material: dict[str, Any] = {
        "schema_version": ACCEPTANCE_PACKET_SCHEMA_VERSION,
        "packet_id": packet_id or f"packet.{uuid.uuid4().hex[:24]}",
        "created_at": created_at or _utc_now(),
        "original_request": original_request,
        "artifact_summary": {
            "kind": artifact_kind,
            "reference": artifact_reference,
            "summary": artifact_summary,
        },
        "audit_envelopes": env_refs,
        "execution_receipts": receipt_refs,
        "open_findings": open_findings,
        "open_unknowns": open_unknowns,
        "human_decisions_required": decisions,
        "residual_risks": [str(item) for item in residual_risks],
        "final_human_decision": {
            "status": "pending",
            "decided_by": "",
            "decided_at": "",
            "rationale": "",
        },
    }
    sealed = {
        **material,
        "packet_digest": {"algorithm": "sha256", "value": sha256_canonical(material)},
    }
    return validate_acceptance_packet_v2(sealed, strict=False)


def validate_acceptance_packet_v2(
    packet: Mapping[str, Any],
    *,
    strict: bool = True,
) -> dict[str, Any]:
    """Validate packet schema, digest integrity, and human-decision completeness."""
    if not isinstance(packet, Mapping):
        raise AcceptancePacketError("Acceptance packet must be a JSON object")
    try:
        validate_against_v2_schema("acceptance-packet", packet)
    except StrictSchemaError as exc:
        raise AcceptancePacketError(str(exc)) from exc

    material = copy.deepcopy(dict(packet))
    recorded = material.pop("packet_digest", None)
    expected = sha256_canonical(material)
    if not isinstance(recorded, Mapping) or recorded.get("value") != expected:
        raise AcceptancePacketError("packet_digest mismatch: acceptance packet appears tampered")

    decision = packet["final_human_decision"]
    if decision["status"] in DECIDED_STATUSES:
        for field_name in ("decided_by", "decided_at", "rationale"):
            if not str(decision.get(field_name, "")).strip():
                raise AcceptancePacketError(
                    f"final_human_decision.{field_name} is required when status={decision['status']!r}"
                )

    if strict:
        if not packet["audit_envelopes"]:
            raise AcceptancePacketError("audit_envelopes must not be empty in strict mode")
        if not packet["execution_receipts"]:
            raise AcceptancePacketError("execution_receipts must not be empty in strict mode")

    return copy.deepcopy(dict(packet))


__all__ = [
    "ACCEPTANCE_PACKET_SCHEMA_VERSION",
    "AcceptancePacketError",
    "build_acceptance_packet_v2",
    "validate_acceptance_packet_v2",
]
