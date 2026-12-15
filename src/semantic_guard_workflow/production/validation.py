"""Bound the public structured entry point. Data is never used to select code or files."""

from __future__ import annotations

import json
import re

from .routing import AXES, PHASES, TRIGGERS

MAX_BYTES = 1024 * 1024
ACTORS = ("user", "ai", "external", "unknown")
PURPOSES = ("fact", "definition", "proposal")
SHA = re.compile("[0-9a-f]{64}")


class Invalid(ValueError):
    pass


def require(ok, why):
    if not ok:
        raise Invalid(why)


def canonical(x):
    return json.dumps(x, sort_keys=True, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode()


def unique(pairs):
    out = {}
    for k, v in pairs:
        require(k not in out, "duplicate key")
        out[k] = v
    return out


def parse(data: bytes):
    require(len(data) <= MAX_BYTES, "document too large")

    def reject(_):
        raise Invalid("numbers must be integers")

    return json.loads(
        data.decode("utf-8"), object_pairs_hook=unique, parse_float=reject, parse_constant=reject
    )


def fields(x, required=(), optional=()):
    require(
        type(x) is dict and set(required) <= x.keys() <= set(required) | set(optional),
        "missing or extra field",
    )


def many(xs, n=128):
    require(type(xs) is list and len(xs) <= n, "array size or type")
    return xs


def label(v):
    require(type(v) is str and 0 < len(v) <= 128 and v == v.strip() and v.isprintable(), "invalid identifier")
    return v


def ids(xs, n=128):
    for k in many(xs, n):
        label(k)
    require(len(xs) == len(set(xs)), "duplicate identifier")
    return xs


def phrases(xs):
    """These are short, verbatim parts of a reading, not identifiers.

    Japanese quoted titles may contain an ideographic space. Test spacing without
    changing the source bytes, the comparison or the observation fingerprint.
    """
    for part in many(xs, 24):
        require(type(part) is str, "reading phrase")
        label(part.replace("\u3000", " "))
    require(len(set(xs)) == len(xs), "duplicate reading phrase")


def string(v):
    require(type(v) is str and len(v) <= 262144, "invalid text")


def hash_value(v):
    require(type(v) is str and SHA.fullmatch(v), "sha256")


def locate(payload):
    """Resolve literal text before any normalization. Offsets count Unicode code points."""
    if "focus" not in payload:
        return {}
    specs = payload["focus"]
    fields(specs, (), ("before", "after"))
    require(specs, "empty focus")
    locations = {}
    for key in ("before", "after"):
        if key not in specs:
            continue
        spec = specs[key]
        fields(spec, ("text",), ("start",))
        sample, whole = spec["text"], payload.get(key, "")
        string(sample)
        require(sample.strip(), "empty focus")
        if "start" in spec:
            start = spec["start"]
            require(
                type(start) is int and 0 <= start <= len(whole) and whole.startswith(sample, start),
                "focus position mismatch",
            )
        else:
            start = whole.find(sample)
            require(start >= 0, "focus not found")
            require(whole.find(sample, start + 1) < 0, "ambiguous focus")
        locations[key] = {"start": start, "end": start + len(sample)}
    return locations


def validate(payload):
    from .chain_input import validate as validate_chain

    fields(
        payload,
        ("schema_version", "context", "phase"),
        (
            "artifact",
            "revision",
            "before",
            "after",
            "signals",
            "focus",
            "reading",
            "sources",
            "claims",
            "dependencies",
            "chain",
        ),
    )
    require(payload["schema_version"] == "production-check/v1", "wrong schema")
    require(
        payload["context"] in ("conversation", "production")
        and type(payload["phase"]) is str
        and payload["phase"] in PHASES,
        "context or phase",
    )
    require(len(canonical(payload)) <= MAX_BYTES, "document too large")
    for k in ("before", "after"):
        string(payload.get(k, ""))
    signals = ids(payload.get("signals", []), len(TRIGGERS))
    require(set(signals) <= TRIGGERS, "unknown signal")
    if payload["context"] == "conversation":
        return {}
    label(payload.get("artifact"))
    label(payload.get("revision"))
    if "reading" in payload:
        reading = payload["reading"]
        fields(reading, ("by", "before", "after"), ("purpose",))
        if "purpose" in reading:
            require(reading["purpose"] in PURPOSES, "reading purpose")
        require(reading["by"] in ("ai", "user"), "reading author")
        for when in ("before", "after"):
            fields(reading[when], (), AXES)
            for xs in reading[when].values():
                phrases(xs)
        require(payload.get("before", "").strip() or payload.get("after", "").strip(), "readings need text")
    source_ids = []
    for r in many(payload.get("sources", []), 96):
        fields(r, ("id", "parents"), ("text", "sha256", "actor", "origin", "method"))
        source_ids.append(label(r["id"]))
        if r["parents"] is not None:
            ids(r["parents"], 96)
        require(r.get("actor", "unknown") in ACTORS, "actor")
        for k in ("origin", "method"):
            if k in r:
                label(r[k])
        if "text" in r:
            string(r["text"])
            require(r["text"].strip() and "sha256" not in r, "empty or ambiguous document")
        if "sha256" in r:
            hash_value(r["sha256"])
    ids(source_ids, 96)
    claims = []
    for c in many(payload.get("claims", []), 48):
        fields(c, ("id", "source", "checks"), ("speaker", "reader", "purpose"))
        claims.append(label(c["id"]))
        label(c["source"])
        ids(c["checks"], 32)
        require(c.get("speaker", "unknown") in ACTORS and c.get("reader", "unknown") in ACTORS, "attribution")
        require(c.get("purpose", "fact") in PURPOSES, "purpose")
    ids(claims)
    require(
        not source_ids
        or claims
        or (
            type(payload.get("dependencies")) is dict
            and {"declared_by", "observed_by"} <= payload["dependencies"].keys()
        ),
        "sources need a claim or inventory",
    )
    if "dependencies" in payload:
        d = payload["dependencies"]
        fields(
            d,
            ("changed", "outputs", "uses"),
            ("observed", "probes", "complete", "documents", "declared_by", "observed_by"),
        )
        for k in ("declared_by", "observed_by"):
            if k in d:
                label(d[k])
        require(ids(d["changed"], 64), "missing premise")
        ids(d["outputs"])
        require(type(d.get("complete", False)) is bool, "coverage")
        if d.get("complete"):
            require("observed" in d, "explicit observations required for complete coverage")
        for k in ("uses", "observed"):
            for e in many(d.get(k, []), 256):
                require(type(e) is list and len(e) == 2, "edge")
                label(e[0])
                label(e[1])
        for p in many(d.get("probes", []), 64):
            fields(p, ("source", "target", "before", "after", "isolated"))
            label(p["source"])
            label(p["target"])
            hash_value(p["before"])
            hash_value(p["after"])
            require(type(p["isolated"]) is bool, "probe isolation")
        docs = []
        for r in many(d.get("documents", []), 64):
            fields(r, ("id", "text"))
            docs.append(label(r["id"]))
            string(r["text"])
        ids(docs)
    if "chain" in payload:
        validate_chain(payload["chain"])
    require(
        payload.get("before", "").strip()
        or payload.get("after", "").strip()
        or signals
        or claims
        or "dependencies" in payload
        or "chain" in payload,
        "empty event",
    )
    return locate(payload)
