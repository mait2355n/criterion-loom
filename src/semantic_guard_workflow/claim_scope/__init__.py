"""Claim-local review. No ledger, model invocation, or external approval."""

from __future__ import annotations

import re
from typing import Any

from . import engine
from .engine import EngineError, digest
from .validation import Invalid, bounds, canonical, check, shape, text, validate

RESULT = "claim-scope-result/v1"
CONTROL = ("schema_version", "status", "mode", "human_decision", "through_end", "input_sha256")
CLAIM = ("id", "source", "kind", "state", "depends", "reasons")
EDIT = ("id", "source", "state", "chosen", "held", "clarifies")
TRACE = (
    "span",
    "quote",
    "key",
    "act",
    "actor",
    "origin",
    "writer",
    "interpreted_by",
    "binding",
    "subject_evidence",
    "multiplicity",
)


def error(code: str) -> dict[str, Any]:
    return {
        "schema_version": RESULT,
        "status": "error",
        "error": {"code": code},
        "human_decision": "pending",
        "external_effects": False,
    }


def control_hash(report: dict) -> str:
    controls = {k: report[k] for k in CONTROL}
    controls["trace_version"] = report["trace_version"]
    for key, fields in (("claims", CLAIM + TRACE + ("value", "sign")), ("changes", EDIT + TRACE + ("target",))):
        controls[key] = [{k: row[k] for k in fields} for row in report[key]]
    return digest(canonical(controls))


def normalize(events, documents, reviews, gaps):
    from .grounding import inspect_event

    entries = []
    issues = []
    sources = {s["id"]: s["text"] for s in documents}
    for raw in events:
        event = dict(raw)
        direct, warnings = inspect_event(event, sources[event["source"]], entries, reviews.get(event["id"]))
        if event["id"] in gaps:
            direct = False
            if "decision_context_omitted" not in warnings:
                warnings.append("context_requires_review")
        warnings.extend(event["linkProblems"])
        event["directSpeech"] = direct
        if warnings:
            event["binding"] = "tentative"
            issues.append(
                {
                    "id": event["id"],
                    "issues": warnings,
                    **({"evidence": gaps[event["id"]]} if event["id"] in gaps else {}),
                }
            )
        entries.append(event)
    return entries, issues


def structured(payload: dict) -> dict:
    events = validate(payload)
    fingerprint = digest(canonical({k: v for k, v in payload.items() if k != "witness"}))
    witnessed = None
    if "witness" in payload:
        w = payload["witness"]
        shape(w, ["input_sha256"])
        key = w["input_sha256"]
        check(type(key) is str and re.fullmatch(r"[0-9a-f]{64}", key), "invalid_witness")
        witnessed = key == fingerprint
    complete = payload["through_end"] and witnessed is not False
    from .decision import crosscheck
    from .links import annotate

    annotate(events, {s["id"]: s["text"] for s in payload["sources"]})
    reviews, review_code, gaps = crosscheck(events, payload["sources"])
    work, issues = normalize(events, payload["sources"], reviews, gaps)
    frames = [
        {
            "id": e["id"],
            "key": e["key"],
            "actor": e["actor"],
            "linkClear": e["linkClear"],
            "directSpeech": e["directSpeech"],
            "origin": e["origin"],
            "writer": e["writer"],
            "act": e["act"],
            "binding": e["binding"],
            "value": e.get("value", ""),
            "multiplicity": e["multiplicity"],
            "sign": e["sign"],
            "depends": e["depends"],
            "needs": e.get("needs", []),
            "clarifies": e.get("clarifies", ""),
            "selector": e["selector"],
            "refs": e["refs"],
            "ordinal": e["ordinal"],
        }
        for e in work
    ]
    check(sum(e["act"] == "replace" for e in frames) + len(frames) <= 96, "result_too_large")
    core, method, used = engine.run({"through_end": complete, "events": frames})
    check(review_code is None or review_code == used, "engine_unavailable")
    submitted = {e["id"]: e for e in events}
    for event in work:
        if "reading_evidence" in event:
            check(event["reading_evidence"]["program_sha256"] == used, "engine_unavailable")
            submitted[event["id"]]["reading_evidence"] = event["reading_evidence"]
    claims = []
    active_ids = set()

    def public(row):
        item = submitted[row["id"]]
        evidence = {
            k: v for k, v in item.items() if k not in ("selector", "refs", "ordinal", "linkProblems", "linkClear")
        }
        if item["id"] in reviews:
            evidence["decision_review" if item["key"]["kind"] == "decision" else "meaning_review"] = reviews[
                item["id"]
            ]
        if item["act"] == "withdraw":
            del evidence["sign"]
        evidence["subject_evidence"] = {**item["subject_evidence"], "clear": item["linkClear"]}
        return dict(evidence, kind=item["key"]["kind"], **{k: v for k, v in row.items() if k != "id"})

    for row in core["claims"]:
        part = public(row)
        check(all(x in active_ids for x in part["depends"]), "dependency_not_created")
        active_ids.add(part["id"])
        part["reasons"] = sorted(set(part["reasons"]))
        if part["unmet"]:
            issues.append({"id": part["id"], "issues": ["missing_required_claim"]})
        if part["value_checks"]:
            issues.append(
                {"id": part["id"], "issues": ["multiplicity_unconfirmed"], "review": part["value_checks"]}
            )
        claims.append(part)
    changes = [public(row) for row in core["changes"]]
    clarified = {c["clarifies"]: c["id"] for c in changes if c["state"] == "applied" and c.get("clarifies")}
    for operation in changes:
        operation.setdefault("clarifies", None)
        if operation["id"] in clarified:
            operation["resolved_by"] = clarified[operation["id"]]
        elif operation["state"] == "mismatch":
            issues.append(
                {"id": operation["id"], "issues": ["selector_key_mismatch"], "review": operation["held"]}
            )
    if witnessed is False:
        issues.append({"issues": ["witness_mismatch"]})
    if not payload["through_end"]:
        issues.append({"issues": ["incomplete_history"]})
    report = {
        "schema_version": RESULT,
        "mode": "structured",
        "status": "ok",
        "trace_version": "trace/v1",
        "engine": method,
        "program_sha256": used,
        "input_sha256": fingerprint,
        "human_decision": "pending",
        "through_end": complete,
        "witness_match": witnessed,
        "external_effects": False,
        "claims": claims,
        "changes": changes,
        "issues": issues,
    }
    report["control_sha256"] = control_hash(report)
    return report


def audit_claim_scope(payload: dict[str, Any]) -> dict[str, Any]:
    try:
        bounds(payload)
        if "text" in payload:
            shape(payload, ["text"])
            from .reading import inspect_text

            return inspect_text(text(payload["text"], 1200))
        return structured(payload)
    except Invalid as exc:
        return error(str(exc))
    except (EngineError, OSError):
        return error("engine_unavailable")
    except (TypeError, KeyError, ValueError, IndexError, RecursionError, OverflowError):
        return error("unverified_input")
