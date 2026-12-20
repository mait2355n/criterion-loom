"""Check the JSON contract of Main.auditProduction and Chain.{Preview,Analyze}.

Only paths from the contract and array indices appear in diagnostics. Broken
references and conflicting facts are evidence for Lean to report, not input errors.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping, Sequence
from typing import Any

from semantic_guard.formal import KernelExecutionError

_STAGES = ("request", "spec", "design")
_FINDINGS = ("met", "unmet", "missing", "conflict", "unconfirmed")


def _record(value: Any, path: str, *keys: str) -> Mapping[str, Any]:
    if isinstance(value, Mapping):
        for key in keys:
            if key not in value:
                raise ValueError(f"{path}.{key} is required")
        return value
    raise ValueError(f"{path} must be an object")


def _array(value: Any, path: str) -> Sequence[Any]:
    # The Python API also accepts tuples, which serialize as JSON arrays.
    if isinstance(value, (list, tuple)):
        return value
    raise ValueError(f"{path} must be an array")


def _string(value: Any, path: str) -> str:
    if isinstance(value, str):
        return value
    raise ValueError(f"{path} must be a string")


def _strings(value: Any, path: str) -> Sequence[str]:
    items = _array(value, path)
    for i, item in enumerate(items):
        _string(item, f"{path}[{i}]")
    return items


def _label(value: Any, path: str, labels: set[str]) -> None:
    name = _string(value, path)
    # Lean's trimAscii only considers these four characters whitespace.
    if not name.strip(" \t\n\r") or name in labels:
        raise ValueError(f"{path} must be nonblank and unique")
    labels.add(name)


def _formula(value: Any, path: str, size: int) -> None:
    clauses = _array(value, path)
    if len(clauses) > 128:
        raise ValueError(f"{path} must contain at most 128 clauses")
    for i, clause in enumerate(clauses):
        terms = _array(clause, f"{path}[{i}]")
        if len(terms) > 40:
            raise ValueError(f"{path}[{i}] must contain at most 40 references")
        for j, term in enumerate(terms):
            if type(term) is not int or not 1 <= abs(term) <= size:
                raise ValueError(f"{path}[{i}][{j}] must be a signed field number from 1 to {size}")


def _rule(value: Any, path: str, draft: bool) -> None:
    row = _record(value, path, "name", "fields", *_STAGES, "seen")
    _string(row["name"], f"{path}.name")
    fields = _array(row["fields"], f"{path}.fields")
    if not 1 <= len(fields) <= 10:
        raise ValueError(f"{path}.fields must contain 1 to 10 entries")
    labels: set[str] = set()
    for i, field in enumerate(fields):
        _label(field, f"{path}.fields[{i}]", labels)

    if draft and all(row[key] is None for key in _STAGES):
        raise ValueError(f"At least one of {path}.request, {path}.spec or {path}.design must be non-null")
    for key in _STAGES:
        if not draft or row[key] is not None:
            _formula(row[key], f"{path}.{key}", len(fields))

    if draft and row["seen"] is None:
        return
    seen = _array(row["seen"], f"{path}.seen")
    if len(seen) != len(fields):
        raise ValueError(f"{path}.seen must have one observation per field")
    for i, item in enumerate(seen):
        if not isinstance(item, bool) and not (draft and item is None):
            expected = "a boolean or null" if draft else "a boolean"
            raise ValueError(f"{path}.seen[{i}] must be {expected}")


def _flow(value: Any, path: str, draft: bool) -> None:
    row = _record(value, path, "name", "facts", "jobs")
    _string(row["name"], f"{path}.name")
    facts = _array(row["facts"], f"{path}.facts")
    jobs = _array(row["jobs"], f"{path}.jobs")
    for key, items in (("facts", facts), ("jobs", jobs)):
        if not 1 <= len(items) <= 512:
            raise ValueError(f"{path}.{key} must contain 1 to 512 entries")

    labels: set[str] = set()
    for i, fact in enumerate(facts):
        location = f"{path}.facts[{i}]"
        if draft:
            entry = _record(fact, location, "name", "value")
            _label(entry["name"], f"{location}.name", labels)
            fact = entry["value"]
            location += ".value"
        if fact not in _FINDINGS:
            raise ValueError(f"{location} must be a supported finding state")

    for i, job in enumerate(jobs):
        location = f"{path}.jobs[{i}]"
        if draft:
            entry = _record(job, location, "name", "op", "left", "right")
            _label(entry["name"], f"{location}.name", labels)
            _string(entry["left"], f"{location}.left")
            _string(entry["right"], f"{location}.right")
            if "expected" in entry:
                _strings(entry["expected"], f"{location}.expected")
            op, op_path = entry["op"], f"{location}.op"
        else:
            parts = _array(job, location)
            if len(parts) != 3:
                raise ValueError(f"{location} needs a connective and two references")
            for j in (1, 2):
                if type(parts[j]) is not int or parts[j] < 0:
                    raise ValueError(f"{location}[{j}] must be a nonnegative integer")
            op, op_path = parts[0], f"{location}[0]"
        if op not in ("and", "or"):
            raise ValueError(f"{op_path} must be 'and' or 'or'")


def _chain(value: Any, path: str) -> None:
    chain = _record(value, path, "schema", "rules", "flow")
    if chain["schema"] not in ("production-chain/draft-v1", "production-chain/inputs-v1"):
        raise ValueError(f"{path}.schema must be production-chain/draft-v1 or production-chain/inputs-v1")
    draft = chain["schema"] == "production-chain/draft-v1"
    rules = _array(chain["rules"], f"{path}.rules")
    flow = _array(chain["flow"], f"{path}.flow")
    if not 1 <= len(rules) + len(flow) <= 256:
        raise ValueError(f"{path} must contain 1 to 256 entries across rules and flow")
    for i, rule in enumerate(rules):
        _rule(rule, f"{path}.rules[{i}]", draft)
    for i, row in enumerate(flow):
        _flow(row, f"{path}.flow[{i}]", draft)


def validate_production_input(payload: Mapping[str, Any]) -> None:
    ids = ("ids", "roots", "unknown", "changed", "outputs")
    edges = ("parents", "declared", "observed", "probes")
    _record(payload, "production", *ids, *edges, "claims", "reading", "chain")
    for key in ids:
        _strings(payload[key], f"production.{key}")
    for key in edges:
        for i, edge in enumerate(_array(payload[key], f"production.{key}")):
            path = f"production.{key}[{i}]"
            if len(_strings(edge, path)) != 2:
                raise ValueError(f"{path} must contain exactly two strings")
    for i, claim in enumerate(_array(payload["claims"], "production.claims")):
        path = f"production.claims[{i}]"
        row = _record(claim, path, "id", "source", "checks")
        _string(row["id"], f"{path}.id")
        _string(row["source"], f"{path}.source")
        _strings(row["checks"], f"{path}.checks")
    for i, axis in enumerate(_array(payload["reading"], "production.reading")):
        path = f"production.reading[{i}]"
        row = _record(axis, path, "axis", "before", "after")
        _string(row["axis"], f"{path}.axis")
        _strings(row["before"], f"{path}.before")
        _strings(row["after"], f"{path}.after")
    if payload["chain"] is not None:
        _chain(payload["chain"], "production.chain")


# Responses are decoded JSON. Verify complete rows and their correspondence to
# the request before any value can be used as evidence. Do not re-evaluate the
# graph, the truth of formulas, or the relation reported by Lean.
def _require(condition: bool) -> None:
    if not condition:
        raise KernelExecutionError("Invalid production kernel response")


def _items(value: Any) -> list[Any]:
    if isinstance(value, list):
        return value
    raise KernelExecutionError("Expected an array in the production kernel response")


def _ids(value: Any, allowed: set[str] | None = None) -> None:
    for item in _items(value):
        _require(isinstance(item, str) and (allowed is None or item in allowed))


def _usage_output(payload: Mapping[str, Any], usage: Mapping[str, Any]) -> None:
    outputs = set(payload["outputs"])
    for key in ("declared", "observed_reach", "review", "new", "outside"):
        _ids(usage[key], outputs)
    _require(Counter(usage["review"] + usage["outside"]) == Counter(payload["outputs"]))

    for key, supplied in (("missing", "observed"), ("probe_only", "probes")):
        available = Counter(map(tuple, payload[supplied]))
        for edge in _items(usage[key]):
            # Every input edge is already a pair of strings.
            pair = tuple(_items(edge))
            _require(available[pair] > 0)
            available[pair] -= 1
    for route in _items(usage["routes"]):
        _require(isinstance(route["from"], str))
        _ids(route["to"], outputs)


def _chain_output(chain: Any, output: Any) -> None:
    if chain is None:
        _require(output is None)
        return
    draft = chain["schema"] == "production-chain/draft-v1"
    schema = "production-chain/draft-results-v1" if draft else "production-chain/results-v1"
    _require(output["schema"] == schema)
    for rule, row in zip(chain["rules"], _items(output["rules"]), strict=True):
        _require(row["name"] == rule["name"])
        if draft:
            _require(row["fields"] == list(rule["fields"]))
    for flow, row in zip(chain["flow"], _items(output["flow"]), strict=True):
        _require(row["name"] == flow["name"])
        for job, result in zip(flow["jobs"], _items(row["jobs"]), strict=True):
            _require(result["value"] is None or result["value"] in _FINDINGS)
            if draft:
                _require(result["name"] == job["name"])


def validate_production_output(payload: Mapping[str, Any], output: Mapping[str, Any]) -> None:
    """Reject a malformed or mismatched response before building formal evidence."""
    try:
        _ids(output["changed_axes"], {row["axis"] for row in payload["reading"]})
        roots = set(payload["roots"])
        unknown = set(payload["unknown"])
        names = set(payload["ids"])
        for name, origin in zip(payload["ids"], _items(output["origins"]), strict=True):
            _require(origin["id"] == name and isinstance(origin["complete"], bool))
            _ids(origin["nodes"])
            _ids(origin["roots"], roots)
            _ids(origin["unknown"], unknown)
            _ids(origin["cycles"], names)
        for claim, row in zip(payload["claims"], _items(output["claims"]), strict=True):
            _require(row["id"] == claim["id"] and row["source"] == claim["source"])
            for name, check in zip(claim["checks"], _items(row["checks"]), strict=True):
                _require(check["id"] == name and check["relation"] in ("shared", "disjoint", "unknown"))
                _ids(check["roots"], roots)
                _ids(check["shared_nodes"])
        _usage_output(payload, output["usage"])
        _chain_output(payload["chain"], output["chain"])
    except (KeyError, TypeError, ValueError) as exc:
        # Missing fields, non-objects or a length mismatch in a strict zip
        # belong to kernel execution, never to the caller's input diagnostics.
        raise KernelExecutionError("Invalid production kernel response") from exc
