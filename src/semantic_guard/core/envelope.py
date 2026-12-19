"""Unified ``semantic-guard-audit/v2`` envelope builder, validator, and invariant gate."""

from __future__ import annotations

import copy
import json
import uuid
from collections.abc import Mapping, Sequence
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path
from typing import Any

from jsonschema import ValidationError

from .models import (
    AcceptanceStatus,
    AuditEnvelope,
    AuditFinding,
    ContentDigest,
    Disposition,
    EvidenceItem,
    GovernanceState,
    HumanDecisionItem,
    ObligationState,
    ObligationVerdict,
    SubjectRef,
    UnknownItem,
    tier_satisfies,
)
from .strict_schema import (
    StrictDraft202012Validator,
    StrictSchemaError,
    sha256_canonical,
    strict_format_checker,
)

V2_ENVELOPE_SCHEMA_VERSION = "semantic-guard-audit/v2"
KNOWN_V2_SCHEMA_NAMES = frozenset({"audit-envelope", "execution-receipt", "acceptance-packet"})
_BLOCKING_NON_PASS_STATES = frozenset(
    {
        ObligationState.REFUTED.value,
        ObligationState.CONFLICT.value,
        ObligationState.INVALID.value,
        ObligationState.UNPROVED.value,
    }
)


class EpistemicInvariantError(ValueError):
    """Raised when an audit envelope violates a mandatory epistemic invariant."""


def _utc_now_rfc3339() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def v2_schema_directory() -> Path:
    """Resolve the repository's ``schemas/v2`` directory."""
    # src/semantic_guard/core/envelope.py -> repository root is 3 levels up
    repo_candidate = Path(__file__).resolve().parents[3] / "schemas" / "v2"
    if repo_candidate.is_dir():
        return repo_candidate
    pkg_candidate = Path(__file__).resolve().parents[1] / "schemas" / "v2"
    if pkg_candidate.is_dir():
        return pkg_candidate
    raise FileNotFoundError("Could not locate v2 JSON schemas directory")


@lru_cache(maxsize=8)
def load_v2_schema(name: str) -> dict[str, Any]:
    """Load a closed v2 JSON Schema by logical name."""
    if name not in KNOWN_V2_SCHEMA_NAMES:
        raise ValueError(
            f"Unknown v2 schema {name!r}; expected one of {sorted(KNOWN_V2_SCHEMA_NAMES)}"
        )
    path = v2_schema_directory() / f"{name}.schema.json"
    return json.loads(path.read_text(encoding="utf-8"))


@lru_cache(maxsize=8)
def _v2_validator(name: str) -> StrictDraft202012Validator:
    schema = load_v2_schema(name)
    return StrictDraft202012Validator(schema, format_checker=strict_format_checker())


def validate_against_v2_schema(name: str, payload: Mapping[str, Any]) -> None:
    """Strictly validate ``payload`` against the named v2 schema."""
    validator = _v2_validator(name)
    errors = sorted(validator.iter_errors(payload), key=lambda err: list(err.path))
    if errors:
        first: ValidationError = errors[0]
        location = "/".join(str(part) for part in first.path) or "$"
        raise StrictSchemaError(f"Schema validation failed at {location}: {first.message}")


def enforce_epistemic_invariants(
    payload: Mapping[str, Any],
    *,
    require_pending_acceptance: bool = True,
) -> None:
    """Enforce non-negotiable epistemic invariants on an audit envelope payload."""
    acceptance = payload.get("acceptance")
    if not isinstance(acceptance, Mapping):
        raise EpistemicInvariantError("Missing or invalid 'acceptance' object")
    if require_pending_acceptance and acceptance.get("status") != AcceptanceStatus.PENDING.value:
        raise EpistemicInvariantError(
            f"Audit engine outputs must leave acceptance.status='pending', "
            f"got {acceptance.get('status')!r}"
        )

    evidence_list = payload.get("evidence")
    obligations_list = payload.get("obligations")
    if not isinstance(evidence_list, Sequence) or not isinstance(obligations_list, Sequence):
        raise EpistemicInvariantError("'evidence' and 'obligations' must be sequences")

    evidence_by_id: dict[str, Mapping[str, Any]] = {}
    for item in evidence_list:
        if not isinstance(item, Mapping):
            raise EpistemicInvariantError("Each evidence entry must be an object")
        eid = item.get("evidence_id")
        if not isinstance(eid, str) or not eid:
            raise EpistemicInvariantError("Each evidence entry must have a non-empty evidence_id")
        if eid in evidence_by_id:
            raise EpistemicInvariantError(f"Duplicate evidence_id: {eid!r}")
        evidence_by_id[eid] = item

    disposition = payload.get("disposition")
    seen_obligations: set[str] = set()
    for ob in obligations_list:
        if not isinstance(ob, Mapping):
            raise EpistemicInvariantError("Each obligation entry must be an object")
        oid = ob.get("obligation_id")
        if not isinstance(oid, str) or not oid:
            raise EpistemicInvariantError("Each obligation must have a non-empty obligation_id")
        if oid in seen_obligations:
            raise EpistemicInvariantError(f"Duplicate obligation_id: {oid!r}")
        seen_obligations.add(oid)

        state = ob.get("state")
        required_tier = ob.get("required_min_tier")
        supporting_ids = ob.get("supporting_evidence_ids", ())
        contradicting_ids = ob.get("contradicting_evidence_ids", ())

        for eid in (*supporting_ids, *contradicting_ids):
            if eid not in evidence_by_id:
                raise EpistemicInvariantError(
                    f"Obligation {oid!r} references unknown evidence_id {eid!r}"
                )

        if state == ObligationState.SATISFIED.value:
            if not supporting_ids:
                raise EpistemicInvariantError(
                    f"Obligation {oid!r} cannot be 'satisfied' without supporting evidence"
                )
            has_sufficient = any(
                tier_satisfies(str(evidence_by_id[eid].get("tier")), str(required_tier))
                for eid in supporting_ids
            )
            if not has_sufficient:
                actual_tiers = [evidence_by_id[eid].get("tier") for eid in supporting_ids]
                raise EpistemicInvariantError(
                    f"Obligation {oid!r} requires tier {required_tier!r} but supporting "
                    f"evidence only provides tiers {actual_tiers!r}"
                )

        if bool(ob.get("blocking")) and state in _BLOCKING_NON_PASS_STATES:
            if disposition == Disposition.PASS.value:
                raise EpistemicInvariantError(
                    f"Disposition cannot be 'pass' while blocking obligation {oid!r} "
                    f"is in state {state!r}"
                )


def derive_disposition(obligations: Sequence[ObligationVerdict]) -> Disposition:
    """Conservatively derive workflow disposition from obligation verdicts."""
    if any(
        ob.blocking
        and ob.state
        in {ObligationState.REFUTED, ObligationState.CONFLICT, ObligationState.INVALID}
        for ob in obligations
    ):
        return Disposition.BLOCK
    if any(ob.blocking and ob.state == ObligationState.UNPROVED for ob in obligations):
        return Disposition.WARN
    return Disposition.PASS


def seal_envelope(envelope: AuditEnvelope) -> dict[str, Any]:
    """Attach ``envelope_digest``, enforce epistemic invariants, and validate schema."""
    material = envelope.material_dict()
    digest = ContentDigest(value=sha256_canonical(material))
    payload = {**material, "envelope_digest": digest.to_dict()}
    enforce_epistemic_invariants(payload, require_pending_acceptance=True)
    validate_against_v2_schema("audit-envelope", payload)
    return payload


def build_audit_envelope(
    *,
    audit_kind: str,
    subject: SubjectRef,
    obligations: Sequence[ObligationVerdict] = (),
    evidence: Sequence[EvidenceItem] = (),
    findings: Sequence[AuditFinding] = (),
    unknowns: Sequence[UnknownItem] = (),
    human_decisions_required: Sequence[HumanDecisionItem] = (),
    governance: GovernanceState | None = None,
    disposition: Disposition | None = None,
    limitations: Sequence[str] = (),
    audit_id: str | None = None,
    recorded_at: str | None = None,
    acceptance_owner: str = "human",
    acceptance_note: str = "",
) -> dict[str, Any]:
    """Construct, seal, and strictly validate a ``semantic-guard-audit/v2`` envelope."""
    effective_disposition = (
        disposition if disposition is not None else derive_disposition(obligations)
    )
    envelope = AuditEnvelope(
        audit_id=audit_id or f"audit.{uuid.uuid4().hex[:24]}",
        audit_kind=audit_kind,
        recorded_at=recorded_at or _utc_now_rfc3339(),
        subject=subject,
        obligations=tuple(obligations),
        evidence=tuple(evidence),
        findings=tuple(findings),
        unknowns=tuple(unknowns),
        human_decisions_required=tuple(human_decisions_required),
        governance=governance or GovernanceState(),
        disposition=effective_disposition,
        limitations=tuple(limitations),
        acceptance_status=AcceptanceStatus.PENDING,
        acceptance_owner=acceptance_owner,
        acceptance_note=acceptance_note,
    )
    return seal_envelope(envelope)


def validate_audit_envelope(
    payload: Mapping[str, Any],
    *,
    require_pending_acceptance: bool = True,
) -> dict[str, Any]:
    """Strictly validate an existing envelope payload, including digest recomputation."""
    if not isinstance(payload, Mapping):
        raise StrictSchemaError("Audit envelope must be a JSON object")
    validate_against_v2_schema("audit-envelope", payload)
    material = copy.deepcopy(dict(payload))
    recorded_digest = material.pop("envelope_digest", None)
    expected_value = sha256_canonical(material)
    if not isinstance(recorded_digest, Mapping) or recorded_digest.get("value") != expected_value:
        raise EpistemicInvariantError(
            "envelope_digest mismatch: payload appears modified after sealing"
        )
    enforce_epistemic_invariants(
        payload, require_pending_acceptance=require_pending_acceptance
    )
    return copy.deepcopy(dict(payload))


__all__ = [
    "EpistemicInvariantError",
    "KNOWN_V2_SCHEMA_NAMES",
    "V2_ENVELOPE_SCHEMA_VERSION",
    "build_audit_envelope",
    "derive_disposition",
    "enforce_epistemic_invariants",
    "load_v2_schema",
    "seal_envelope",
    "v2_schema_directory",
    "validate_against_v2_schema",
    "validate_audit_envelope",
]
