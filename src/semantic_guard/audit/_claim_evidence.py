"""Private advisory projection. Does not change a v2 envelope or grant acceptance.

Adapters validate their input, observations and execution links before calling
assess_claim. Here “supported” is conditional on those declarations, never a
promotion to observed_tool or proof of a respondent's procedure.
"""

from __future__ import annotations

import re
from collections import Counter
from typing import Any

from semantic_guard.core.envelope import validate_audit_envelope
from semantic_guard.core.strict_schema import sha256_canonical

_KINDS = {"direct", "necessary", "derived", "counterexample", "candidate"}
_HASH = re.compile("[a-f0-9]{64}")


def _names(values: list[str]) -> set[str]:
    if (
        not isinstance(values, list)
        or not values
        or not all(isinstance(x, str) and x.strip() for x in values)
        or len(set(values)) != len(values)
    ):
        raise ValueError("expected distinct nonempty identifiers")
    return set(values)


def _groups(sets: list[set[str]]) -> int:
    """Sets sharing any origin, including via a bridge, count as one group."""
    groups: list[set[str]] = []
    for origins in sets:
        distinct = []
        for group in groups:
            if group.isdisjoint(origins):
                distinct.append(group)
            else:
                origins = origins | group
        groups = [*distinct, origins]
    return len(groups)


def assess_claim(
    *,
    claim: str,
    conditions: list[str],
    binding: str,
    evidence: list[dict],
    controls_ok: bool = True,
    ambiguous: bool = False,
) -> dict[str, Any]:
    """Separate observations by *proposition*, version and condition.

    A binding identifies the input, implementation, edition and settings.
    Recompute it from current sources, not from the record being inspected.
    Unknown premises and ungrounded cycles supply no support.
    """
    required = _names(conditions)
    if (
        not isinstance(binding, str)
        or not _HASH.fullmatch(binding)
        or not isinstance(claim, str)
        or not claim.strip()
        or type(controls_ok) is not bool
        or type(ambiguous) is not bool
        or not isinstance(evidence, list)
    ):
        raise ValueError("invalid assessment context")
    links: dict[str, list[str]] = {k: [] for k in conditions}
    seen: set[str] = set()
    ignored: dict[str, str] = {}
    direct: list[set[str]] = []
    sources: Counter[str] = Counter()
    supporting: set[str] = set()
    refuted: set[str] = set()
    deductions: list[tuple[set[str], set[str]]] = []
    for item in evidence:
        key = item["id"]
        if not isinstance(key, str) or not key.strip() or key in seen:
            raise ValueError("invalid or duplicate evidence id")
        seen.add(key)
        if item.get("claim") != claim:
            ignored[key] = "other_claim"
            continue
        if item.get("binding") != binding:
            ignored[key] = "stale_or_unbound"
            continue
        covered = _names(item["conditions"])
        origins = _names(item["origins"])
        kind = item["kind"]
        if kind not in _KINDS:
            raise ValueError("unknown evidence kind")
        if not covered <= required:
            ignored[key] = "out_of_scope"
            continue
        for name in covered:
            links[name].append(key)
        sources.update(origins)
        if kind == "direct":
            direct.append(origins)
            supporting.update(covered)
        elif kind == "counterexample":
            refuted.update(covered)
        elif kind == "derived":
            deductions.append((covered, _names(item["premises"])))
        # Neither necessary nor candidate evidence can discharge an obligation.

    # This record does not certify chains of inferences. A derived value
    # cannot bootstrap another derivation, regardless of evidence order.
    verified_premises = supporting - refuted
    for covered, premises in deductions:
        if premises <= verified_premises:
            supporting.update(covered)

    conflicts = supporting & refuted
    reasons = []
    if not controls_ok:
        reasons.append("invalid_control")
    if ambiguous:
        reasons.append("interpretation_pending")
    if conflicts:
        reasons.append("conflicting_evidence")
    if reasons:
        state = "review"
    elif refuted:
        state = "refuted"
    elif supporting == required:
        state = "supported"
    else:
        state = "unverified"
    # Keep observations even when a failed control prevents their use.
    reliable = set() if not controls_ok or ambiguous else supporting - refuted
    resolved = set() if not controls_ok or ambiguous else refuted - conflicts
    return {
        "claim": claim,
        "binding": binding,
        "state": state,
        "acceptance": "pending",
        "supported": sorted(reliable),
        "refuted": sorted(resolved),
        "unverified": sorted(required - reliable - resolved),
        "conflicts": sorted(conflicts),
        "reasons": reasons,
        "links": links,
        "ignored": ignored,
        "direct_origin_groups": _groups(direct),
        "shared_origins": sorted(key for key, n in sources.items() if n > 1),
        "independence": "not_established",
    }


def production_view(envelope: dict, payload: dict) -> dict:
    """Read the original overall verdict and every supplied logical comparison.

    A logical assignment is not yet a physical witness. A missing field on
    both sides of a comparison is outside the kernel's observation.
    """
    audit = validate_audit_envelope(envelope)
    if audit["audit_kind"] != "production" or audit["subject"]["digest"]["value"] != sha256_canonical(
        payload
    ):
        raise ValueError("production audit belongs to another input")
    outputs = [
        item["metadata"]["kernel_output"]
        for item in audit["evidence"]
        if item["tier"] == "formal_lean" and "kernel_output" in item["metadata"]
    ]
    view = {
        "overall": audit["disposition"],
        "digest": audit["envelope_digest"]["value"],
        "acceptance": "pending",
        "rules": [],
        "formal_result": "unavailable",
    }
    if not outputs:
        return view
    if len(outputs) != 1:
        raise ValueError("ambiguous kernel evidence")
    from .production_contract import validate_production_output

    validate_production_output(payload, outputs[0])
    from ._formula import summarize

    definitions = (payload["chain"] or {}).get("rules", [])
    rows = (outputs[0]["chain"] or {}).get("rules", [])
    for definition, rule in zip(definitions, rows, strict=True):
        # The non-draft kernel does not echo field labels. Bind the actual
        # input order via the validated subject digest, never by rule name.
        expected = summarize(definition)
        for key, words in expected.items():
            actual = rule.get(key)
            if (
                key not in rule
                or (actual is not None and not isinstance(actual, list))
                or (None if actual is None else sorted(actual)) != words
            ):
                raise ValueError(f"condition table differs from kernel output: {key}")
        view["rules"].append(
            {
                "name": rule["name"],
                "fields": rule.get("fields"),
                "issues": rule["issues"],
                "weak-spec": rule["weak-spec"],
                "lost-at-spec": rule["lost-at-spec"],
                "atom_order": list(definition["fields"]),
                "request_satisfiable": None
                if expected["request"] is None
                else bool(expected["request"]),
                "spec_satisfiable": None if expected["spec"] is None else bool(expected["spec"]),
                "weak-design": rule["weak-design"],
                "unwritten": rule.get("unwritten"),
                "scope": "declared_fields_only",
            }
        )
    view["formal_result"] = "available"
    return view
