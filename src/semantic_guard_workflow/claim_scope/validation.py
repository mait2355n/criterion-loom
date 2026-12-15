"""Strict public boundary for claim-scope/v1. Text offsets are Unicode code points."""

from __future__ import annotations

import json
import re

MAX_BYTES = 65536
NAME = re.compile(r"[A-Za-z][A-Za-z0-9_.-]{0,63}")
PEOPLE = {"user", "ai", "external", "unknown"}
KINDS = {"meaning", "report", "request", "proposal", "decision", "conclusion"}
ACTS = {"assert", "quote", "ask", "propose", "infer", "withdraw", "replace"}
CHANGE = {"withdraw", "replace"}


class Invalid(ValueError):
    """Only fixed codes and field names are sent to the caller."""


def check(ok: object, reason: str) -> None:
    if not ok:
        raise Invalid(reason)


def canonical(value: object) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode(
        "utf8"
    )


def parse(raw: bytes) -> dict:
    def unique(fields: list[tuple]) -> dict:
        out = dict(fields)
        check(len(fields) == len(out), "duplicate_field")
        return out

    check(len(raw) <= MAX_BYTES, "input_too_large")
    try:
        item = json.loads(raw.decode("utf8"), object_pairs_hook=unique)
    except Invalid:
        raise
    except (ValueError, RecursionError) as exc:
        raise Invalid("invalid_json") from exc
    check(type(item) is dict, "object_required")
    return item


def shape(row, fields, optional=()):
    check(type(row) is dict and set(fields) <= row.keys() <= set(fields).union(optional), "wrong_fields")


def token(x):
    check(type(x) is str and NAME.fullmatch(x), "invalid_identifier")
    return x


def enum(x, values):
    check(type(x) is str and x in values, "invalid_choice")
    return x


def natural(n):
    check(type(n) is int and 1 <= n <= 2147483647, "positive_integer_required")
    return n


def text(x, n):
    check(type(x) is str and 0 < len(x) <= n and x.strip() and "\0" not in x, "invalid_text")
    return x


def names(xs):
    check(type(xs) is list and len(xs) <= 96, "invalid_list")
    out = [token(x) for x in xs]
    check(len(set(out)) == len(out), "duplicate_ref")
    return out


def bounds(payload):
    try:
        check(type(payload) is dict, "object_required")
        check(len(canonical(payload)) <= MAX_BYTES, "input_too_large")
    except Invalid:
        raise
    except (RecursionError, ValueError, TypeError, OverflowError) as exc:
        raise Invalid("invalid_json") from exc


def parse_selector(t):
    check(type(t) is dict and len(t) == 1, "selector_required")
    name, value = next(iter(t.items()))
    if name == "ordinal":
        return name, [], natural(value)
    if name == "id":
        return name, [token(value)], 0
    if name == "key" and value is True:
        return name, [], 0
    if name == "possible":
        check(value, "empty_targets")
        return name, names(value), 0
    raise Invalid("invalid_selector")


def check_key(key):
    shape(key, ["subject", "kind", "slot", "scope", "time", "version"])
    enum(key["kind"], KINDS)
    for field in ("subject", "slot", "scope", "time"):
        token(key[field])
    natural(key["version"])


def validate(payload):
    shape(payload, ["schema_version", "through_end", "sources", "events"], ["witness"])
    check(payload["schema_version"] == "claim-scope/v1", "unknown_version")
    check(type(payload["through_end"]) is bool, "tail_required")
    sources, events = payload["sources"], payload["events"]
    check(type(sources) is list and 1 <= len(sources) <= 64, "source_count")
    check(type(events) is list and 1 <= len(events) <= 96, "event_count")
    evidence = {}
    for i, s in enumerate(sources):
        shape(s, ["id", "actor", "text"])
        sid = token(s["id"])
        check(sid not in evidence, "duplicate_source")
        evidence[sid] = (i, enum(s["actor"], PEOPLE), text(s["text"], 2048))
    checked = []
    known = set()
    possible_dependencies = set()
    cursor = (-1, -1)
    for event in events:
        shape(
            event,
            ["id", "source", "span", "quote", "key", "act", "origin", "writer", "binding"],
            [
                "value",
                "sign",
                "target",
                "depends",
                "interpreted_by",
                "link",
                "multiplicity",
                "clarifies",
                "needs",
            ],
        )
        ref = token(event["id"])
        check(ref not in known, "duplicate_event")
        known.add(ref)
        sid = token(event["source"])
        check(sid in evidence, "source_missing")
        index, actor, raw = evidence[sid]
        span = event["span"]
        check(type(span) is list and len(span) == 2 and all(type(x) is int for x in span), "invalid_span")
        left, right = span
        check(0 <= left < right <= len(raw) and text(event["quote"], 2048) == raw[left:right], "quote_mismatch")
        check(cursor <= (index, left), "out_of_order")
        cursor = index, left
        key = event["key"]
        check_key(key)
        needs = event.get("needs", [])
        check(type(needs) is list and len(needs) <= 96, "invalid_needs")
        for entry in needs:
            shape(entry, ["key", "value", "sign"])
            check_key(entry["key"])
            text(entry["value"], 512)
            enum(entry["sign"], {"support", "exclude"})
        check(len({canonical(n) for n in needs}) == len(needs), "duplicate_need")
        act = enum(event["act"], ACTS)
        enum(event["origin"], PEOPLE)
        enum(event["writer"], PEOPLE)
        enum(event["binding"], {"explicit", "tentative", "unknown"})
        who = enum(event.get("interpreted_by", "unknown"), PEOPLE)
        if "link" in event:
            link = event["link"]
            shape(link, ["by", "basis", "source", "span", "quote"])
            enum(link["by"], PEOPLE)
            enum(link["basis"], {"stated", "inferred", "assumed"})
            link_id = token(link["source"])
            check(link_id in evidence, "link_source_missing")
            position, by, source = evidence[link_id]
            check(position <= index and by == link["by"], "link_attribution")
            loc = link["span"]
            check(type(loc) is list and len(loc) == 2 and all(type(v) is int for v in loc), "invalid_link_span")
            a, b = loc
            check(0 <= a < b <= len(source) and source[a:b] == text(link["quote"], 2048), "link_quote_mismatch")
        if act != "withdraw":
            text(event.get("value"), 512)
        else:
            check(
                "value" not in event and "sign" not in event and "depends" not in event and "needs" not in event,
                "withdraw_is_not_denial",
            )
        check(("target" in event) == (act in CHANGE), "unexpected_target")
        if act in CHANGE:
            tag, refs, ordinal = parse_selector(event["target"])
            check(ref not in refs, "self_target")
        else:
            tag, refs, ordinal = "", [], 0
        multiplicity = enum(event.get("multiplicity", "unknown"), {"single", "multiple", "unknown"})
        if "clarifies" in event:
            earlier = token(event["clarifies"])
            prior = next((z for z in checked if z["id"] == earlier), None)
            check(
                act in CHANGE
                and tag == "id"
                and prior is not None
                and prior["act"] == act
                and prior["actor"] == actor,
                "clarification_target",
            )
            prefix = r"^先の\s*" + re.escape(earlier) + r"\s*の(?:撤回先|対象|訂正先)を訂正する。"
            rest = re.sub(prefix, "", event["quote"], count=1)
            check(
                rest != event["quote"]
                and re.search(r"(?<![A-Za-z0-9_.-])" + re.escape(refs[0]) + r"(?![A-Za-z0-9_.-])", rest),
                "clarification_evidence",
            )
        sign = enum(event.get("sign", "support"), {"support", "exclude"})
        depends = names(event.get("depends", []))
        check(all(k in possible_dependencies for k in depends), "dependency_not_earlier")
        check(act != "infer" or depends or needs, "inference_needs_evidence")
        if act != "withdraw":
            possible_dependencies.add(ref)
        checked.append(
            dict(
                event,
                actor=actor,
                interpreted_by=who,
                depends=depends,
                multiplicity=multiplicity,
                sign=sign,
                selector=tag,
                refs=refs,
                ordinal=ordinal,
            )
        )
    return checked
